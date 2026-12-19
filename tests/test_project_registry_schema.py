"""The project-settings schema and the schema-driven ``init`` generator
(CR-MDB-043 §S1–§S2; PRD D3.1, amended 2026-09-26).

``modelb_axi/project_schema.toml`` declares every project-registry key once —
its file, scope, source (``ask`` / ``derive`` / ``capture``), validation and
readers — and ``modelb-axi init`` asks, derives, validates, previews and renders
a project's settings from it alone.

Seams these tests pin (GREEN implements them):

* the schema is ONE top-level TOML array of tables, one table per key, each keyed
  by its ``name`` field (§S1 lists ``name`` as a field);
* ``scaffold.PROJECT_SCHEMA_PATH`` — the default schema path, the packaged
  ``modelb_axi/project_schema.toml`` — is read by ``run_init`` AT CALL TIME, so a
  test swaps in a fixture schema with ``mock.patch.object``;
* ``scaffold.load_schema(path)`` loads and checks a schema, raising
  :class:`scaffold.ScaffoldError` naming an unknown derive/validate rule;
* an ``ask`` key's value is read from the ``argparse`` dest of its flag
  (``--team-lead`` -> ``team_lead``), exactly as argparse names it.

Every ``modelb-axi`` run is sandboxed: ``--target``/``--modelb-home`` under a
temp dir and ``HOME``, ``MODELB_HOME``, ``XDG_DATA_HOME``,
``PI_CODING_AGENT_DIR`` pointed there. The one read outside the sandbox is
Crucible's installed python client, resolved through
``~/.crucible/crucible-clients.json`` (skipped, naming it, when absent) and run
against an in-test stub server on an ephemeral port.

Stdlib only.
"""

import argparse
import contextlib
import datetime
import http.server
import io
import json
import os
import re
import shutil
import site
import subprocess
import sys
import tempfile
import threading
import tomllib
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import modelb_axi
from modelb_axi import agents as _agents
from modelb_axi import cli as _cli
from modelb_axi import permission_policy as _permission_policy
from modelb_axi import scaffold, workflows
from modelb_axi.hooks import compile_wiring
from tests import test_agents_verb_permission_policy as _policy_pins
from tests._helpers import (
    GIT_ISOLATION_ENV,
    PRODUCTION_BRANCH_KEY,
    SCOPE_PROBING_SKILL_REL,
    decode_axi,
    gh_sandbox_bin,
    gitignore_block,
    installed_crucible_file,
    parse_env_file,
    run_module,
    without_project_bundles,
    write_install_toml,
)
from tests.test_package_publishing import build_wheel

# Imports above: build_wheel is the shared isolated wheel build (MIGRATED at CR-MDB-069 C1 RED,
# §S1); CONFORMING_SAMPLE is CR-MDB-076 §S4's spec-worded sample skill, in tests/_helpers.py since
# test_chrome_ui_relay_skill was deleted (2026-12-19).
REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = REPO_ROOT / "modelb_axi" / "project_schema.toml"
SCHEMA_WHEEL_MEMBER = "modelb_axi/project_schema.toml"

#: The keys the schema declares — every one of these: §S1's eight, plus CR-MDB-045
#: §S4's lean-ctx ``KNOWLEDGE_CATEGORY`` (MIGRATED at CR-MDB-045 C2 RED), plus
#: CR-MDB-047 §S2's ``SANDESH_ADDRESS`` (MIGRATED at CR-MDB-047 C1 RED), plus
#: CR-MDB-068 §S1's ``RELEASE_TARGETS`` (MIGRATED at CR-MDB-068 C1 RED (§S1)).
# MIGRATED at CR-MDB-118 (§S1.1): WORKFLOW_ORCHESTRATOR takes ORCHESTRATOR_LABEL's place.
# MIGRATED at CR-MDB-118 (VERIFY F2, PRD D6 2026-12-06): no test asserts it as the exact key
# set; each checks these keys present and the retired ORCHESTRATOR_LABEL absent.
# MIGRATED at CR-MDB-100 (§S4.1, §S4.5): the ask key ORCHESTRATION_MODE joins them.
# MIGRATED at CR-MDB-082 (§S5.1): the derived MODELB_VERSION joins them.
SCHEMA_KEYS = frozenset({
    "PROJECT_NAME", "PROJECT_TOKEN", "PROJECT_ACRONYM", "ORCHESTRATION_MODE",
    "WORKFLOW_ORCHESTRATOR",
    "REPO_OWNER", "PROJECT_STACKS", "CRUCIBLE_PROJECT_KEY", "SANDESH_PROJECT",
    "KNOWLEDGE_CATEGORY", "SANDESH_ADDRESS", "RELEASE_TARGETS", "MODELB_VERSION",
    # MIGRATED at CR-MDB-115 (§S1): the optional ask key PROJECT_VISIBILITY joins them.
    "PROJECT_VISIBILITY",
    # MIGRATED at CR-MDB-123 (§S3.1): the derived root key PRODUCTION_BRANCH joins them.
    "PRODUCTION_BRANCH",
})
# MIGRATED at CR-MDB-068 C3 RED (§S8): SKILL_LISTED_KEYS (SCHEMA_KEYS minus RELEASE_TARGETS,
# the C1 RED stopgap) is retired — the model-b skill's §4.1 list names every schema key.


#: Today's ask keys and their `init` flags (the flag names do not change).
ASK_FLAGS = {
    "PROJECT_NAME": "--name",
    "PROJECT_TOKEN": "--token",
    "PROJECT_ACRONYM": "--acronym",
    # MIGRATED at CR-MDB-100 (§S4.1, §S4.5): ORCHESTRATION_MODE is asked by `--mode`.
    "ORCHESTRATION_MODE": "--mode",
    "REPO_OWNER": "--owner",
    "PROJECT_STACKS": "--stacks",
    # MIGRATED at CR-MDB-068 C1 RED (§S1): the optional ask key RELEASE_TARGETS.
    "RELEASE_TARGETS": "--release-targets",
    # MIGRATED at CR-MDB-115 (§S1): the optional ask key PROJECT_VISIBILITY, by `--visibility`.
    "PROJECT_VISIBILITY": "--visibility",
}

#: `init` flags that set no registry key (plan inputs, run switches, globals).
#: MIGRATED at CR-MDB-100 (§S4.1): `--mode` sets ORCHESTRATION_MODE, so it is not among them.
NON_REGISTRY_INIT_FLAGS = frozenset({
    "-h", "--help", "--repo-shape", "--harnesses", "--target",
    "--dry-run", "--no-commit", "--register", "--yes", "--force-managed",
    "--modelb-home",
    # MIGRATED at CR-MDB-094 (§S3.2): the opt-out lives in the committed block, not the registry
    "--tracked-renders",
})

# The scaffold inputs every byte-identity golden below is derived from.
NAME, TOKEN, ACRONYM, OWNER, STACKS = "My Project", "myproj", "MYP", "tester", "python"
DERIVED_SANDESH = "MyProject"
#: The line CR-MDB-047 §S2 adds to every `.env` init writes (its AC's literal form).
ADDRESS_LINE = f'SANDESH_ADDRESS="Mainline - {DERIVED_SANDESH}"\n'
#: What `.env.local`'s comment must no longer say: the overlay is not where the
#: Crucible project key is filled (it moved to `.env`, CR-MDB-043 §S1/§S2).
_ENV_LOCAL_KEY_HINT_RE = re.compile(
    r"crucible|regist(?:er|ering|ration)|project[ _-]?key|projectkey", re.IGNORECASE)

#: The user site of THIS interpreter, resolved before any HOME override, so a
#: sandboxed subprocess still imports what the real user site provides.
_USER_BASE = site.getuserbase()


# ------------------------------------------------------------------ helpers ----


def _scaffold_seam(name: str):
    """A §S2 seam GREEN adds to ``modelb_axi.scaffold`` (``load_schema``,
    ``PROJECT_SCHEMA_PATH``); a ``KeyError`` names it while it is absent."""
    return vars(scaffold)[name]


def _sandbox_env(root: Path) -> dict:
    """The env overrides that pin every home-derived path under ``root``."""
    env = {
        "HOME": root / "home",
        "MODELB_HOME": root / "mbhome",
        "XDG_DATA_HOME": root / "xdg",
        "PI_CODING_AGENT_DIR": root / "pi-agent",
    }
    for path in env.values():
        path.mkdir(parents=True, exist_ok=True)
    out = {k: str(v) for k, v in env.items()}
    out["PYTHONUSERBASE"] = _USER_BASE
    return out


def _init(root: Path, target: Path, *extra: str, mode="solo", shape="standalone",
          name=NAME):
    """A sandboxed ``modelb-axi --yes init`` through the real CLI entry."""
    env = _sandbox_env(root)
    home = env["MODELB_HOME"]
    if not (Path(home) / "install.toml").is_file():
        write_install_toml(home, harnesses=("pi",))
    return run_module(
        "--yes", "init",
        "--name", name, "--token", TOKEN, "--acronym", ACRONYM,
        "--mode", mode, "--repo-shape", shape, "--stacks", STACKS,
        "--owner", OWNER, "--target", str(target), "--modelb-home", home,
        *extra, env_overrides=env, timeout=180,
    )


def _schema_table(path: Path = SCHEMA_PATH) -> tuple[str, list[dict]]:
    """``(table_name, entries)`` of the schema's one top-level array of tables."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    tables = [
        (key, value) for key, value in data.items()
        if isinstance(value, list) and value and all(isinstance(e, dict) for e in value)
    ]
    if len(tables) != 1:
        raise AssertionError(
            f"{path} must hold exactly ONE top-level array of tables (one table "
            f"per key); found {[k for k, _ in tables]}"
        )
    return tables[0]


def _entries_by_name(path: Path = SCHEMA_PATH) -> dict:
    return {e.get("name"): e for e in _schema_table(path)[1]}


def _init_parser() -> argparse.ArgumentParser:
    parser = _cli._build_parser()
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    return sub.choices["init"]


def _registry_value_in(obj, key: str):
    """The value reported for registry ``key`` anywhere in a decoded envelope:
    a mapping ``{key: value}``, a ``{name|key: key, value: v}`` row, or a
    ``"KEY=value"`` string. ``None`` when not reported."""
    if isinstance(obj, dict):
        if isinstance(obj.get(key), str):
            return obj[key]
        if key in (obj.get("name"), obj.get("key")) and isinstance(obj.get("value"), str):
            return obj["value"]
        values = obj.values()
    elif isinstance(obj, list):
        values = obj
    elif isinstance(obj, str) and obj.startswith(key + "="):
        return obj[len(key) + 1:]
    else:
        return None
    for value in values:
        found = _registry_value_in(value, key)
        if found is not None:
            return found
    return None


def _key_lines(text: str, key: str) -> list[str]:
    return [line for line in text.splitlines(keepends=True) if line.startswith(key + "=")]


def _line_before(text: str, key: str) -> str | None:
    """The line directly before ``text``'s one ``<key>=`` line; ``None`` when there is no such
    line, or more than one, or it is the first."""
    lines = text.splitlines()
    found = [i for i, line in enumerate(lines) if line.startswith(key + "=")]
    return lines[found[0] - 1] if len(found) == 1 and found[0] > 0 else None


def _without_keys(text: str, *keys: str) -> str:
    return "".join(
        line for line in text.splitlines(keepends=True)
        if not line.startswith(tuple(k + "=" for k in keys))
    )


# ------------------------------------------------------------------ goldens ----
# Today's (pre-CR-MDB-043) renderings for the inputs above, pinned literally.

#: CR-MDB-118 §S1: the one orchestrator key every `.env` init writes carries, and the key it
#: replaces, which no `.env` init writes carries.
ORCHESTRATOR_KEY = "WORKFLOW_ORCHESTRATOR"
RETIRED_ORCHESTRATOR_KEY = "ORCHESTRATOR_LABEL"


def _golden_env(*, with_stacks: bool, mode: str = "solo") -> str:
    # MIGRATED at CR-MDB-047 C4 FIX (VERIFY F1, spec "Quoting" amended at
    # 5dd8a36): a value containing whitespace is double-quoted whatever its
    # source, so the asked name renders as PROJECT_NAME="My Project" (was
    # PROJECT_NAME=My Project, which direnv rejects).
    # MIGRATED at CR-MDB-118 (§S1.2): the orchestrator's line left the golden (it was
    # ORCHESTRATOR_LABEL=<label>); the callers strip ORCHESTRATOR_KEY and check it, and the
    # retired key's absence, by presence and absence.
    # MIGRATED at CR-MDB-100 (§S4.1, §S4.4): ORCHESTRATION_MODE, root and sub-project, in the
    # schema's order — right before the stripped WORKFLOW_ORCHESTRATOR, so after PROJECT_ACRONYM.
    # MIGRATED at CR-MDB-094 (§S7): the header says gitignored (was
    # "# Project naming registry (CR-MDB-013 scaffold; committed).").
    text = (
        "# Project naming registry (gitignored; machine-local).\n"
        f'PROJECT_NAME="{NAME}"\n'
        f"PROJECT_TOKEN={TOKEN}\n"
        f"PROJECT_ACRONYM={ACRONYM}\n"
        f"ORCHESTRATION_MODE={mode}\n"
        f"REPO_OWNER={OWNER}\n"
    )
    # MIGRATED at CR-MDB-068 C1 RED (§S1): the root .env records RELEASE_TARGETS, empty without
    # --release-targets, right after PROJECT_STACKS; a sub-project's never (scope root).
    # MIGRATED at CR-MDB-082 (§S5.2): the root .env ends MODELB_VERSION=<__version__>; a
    # sub-project's carries none.
    # MIGRATED at CR-MDB-115 (§S1): the root .env records PROJECT_VISIBILITY right after
    # RELEASE_TARGETS — private, as init with no origin and no --visibility settles it; a
    # sub-project's never (scope root).
    return text + (f"PROJECT_STACKS={STACKS}\nRELEASE_TARGETS=\nPROJECT_VISIBILITY=private\n"
                   f"MODELB_VERSION={modelb_axi.__version__}\n" if with_stacks else "")


#: Today's `.gitignore` description of `.env.local` — the one `.gitignore` line
#: the amended AC2 lets change (it must no longer call `.env.local` a registry
#: file; C4 FIX F7).
GOLDEN_GITIGNORE_ENV_LOCAL_COMMENT = "# Local-only registry overlay — never committed.\n"

GOLDEN_GITIGNORE = (
    GOLDEN_GITIGNORE_ENV_LOCAL_COMMENT +
    ".env.local\n"
    "\n"
    "# CR worktrees live inside the repo (inheriting Pi's project trust).\n"
    ".worktrees/\n"
    "\n"
    "# Tooling debris.\n"
    "__pycache__/\n"
    "test-reports/\n"
)


#: CR-MDB-088 §S1: the derived ``KNOWLEDGE_CATEGORY`` every ``.env`` init writes carries.
KNOWLEDGE_LINE = f"KNOWLEDGE_CATEGORY={TOKEN}-workflow\n"


def _golden_sub_agents_md(sub: str) -> str:
    # MIGRATED at CR-MDB-088 (§S1.2, §S2): every sub-project's AGENTS.md carries the rendered
    # lean-ctx section for its own category, whatever the lean-ctx verdict (its content is
    # pinned by tests.test_project_tools_setup).
    return (
        f"# {NAME} / {sub} — sub-project AGENTS.md\n"
        "\n"
        f"Sub-project override for `{sub}/` (token `{TOKEN}`, acronym `{ACRONYM}`). "
        "Tools resolve THIS directory's `.env` registry — never the repo root's on "
        "this sub-project's behalf. Repo-wide conventions live in the root "
        "`AGENTS.md`.\n"
        "\n" + scaffold._render_lean_ctx_section(f"{TOKEN}-workflow")
    )


def _reference_other_files(home: Path, mode: str, scratch: Path) -> dict:
    """Today's bytes for every emitted file init renders WITHOUT any registry
    value — hook instances + compiled wiring + compiler report, agent
    definitions, the permission policy, the research placeholder, and (MIGRATED
    at CR-MDB-068 C2 RED, §S5) the release workflow and its two scripts —
    produced by the modules that own them (none in this CR's scope), into
    ``scratch``. MIGRATED (CR-MDB-060 §S3.1): no memory templates — ``init``
    seeds no ``docs/memory/``."""
    stacks, harnesses = [STACKS], ["pi"]
    files: dict = {"docs/research/.gitkeep": b""}
    instances = scaffold._hook_instances(stacks, mode)
    for instance in instances:
        files[f"hooks/instances/{instance['command']}.toml"] = (
            scaffold._render_instance_toml(instance).encode("utf-8"))
    report = compile_wiring(instances, harnesses, scratch, scaffold._hook_scripts_root(home))
    files["hooks/README.md"] = scaffold._render_hooks_readme(
        report, instances, harnesses).encode("utf-8")
    _agents.render_project(scratch, stacks, harnesses, *scaffold._agent_sources(home))
    # MIGRATED PIN (CR-MDB-045 C5 FIX, finding a): this fixture records no
    # lean-ctx verdict, so init renders the policy for Pi's built-in tools
    # (CR-MDB-045 \u00a7S8); the reference is that form.
    # MIGRATED at CR-MDB-094 (§S5): the policy is rendered for the root it is written under; these
    # bytes are for `scratch` and only place the file in the set, and the byte comparison takes
    # the render for init's target (`_reference_for_target`).
    _permission_policy.place_project_policy(scratch, lean_ctx=False)
    # MIGRATED at CR-MDB-091 (§S2): init writes the project's lean-ctx config at the root, on every
    # verdict; the reference places it through the module that owns it.
    from modelb_axi import lean_ctx_config
    lean_ctx_config.place_project_config(scratch)
    for path in scratch.rglob("*"):
        if path.is_file():
            files[str(path.relative_to(scratch))] = path.read_bytes()
    # MIGRATED at CR-MDB-068 C2 RED (§S5): init renders the release workflow and its two scripts
    # (no --release-targets: no target), from the workflow sources its home resolves.
    # MIGRATED at CR-MDB-115 (§S3): render takes visibility, keyword-only; init with no origin and no
    # --visibility renders private (was workflows.render(stacks, [], <sources>)).
    for rel, text in workflows.render(stacks, [], scaffold._workflow_sources(home),
                                      visibility="private").items():
        files[rel] = text.encode("utf-8")
    return files


def _emitted_files(target: Path) -> set:
    return {
        str(p.relative_to(target)) for p in target.rglob("*")
        if p.is_file() and ".git" not in p.relative_to(target).parts
    }


def _run_init_in_process(env: dict, home: Path, target: Path, schema: Path = SCHEMA_PATH,
                         **fields):
    """``scaffold.run_init`` in process against ``schema`` (sandboxed by
    ``env``); ``fields`` override the default ``init`` args. Returns
    ``(rc, decoded axi, stderr)``."""
    args = argparse.Namespace(
        name=NAME, token=TOKEN, acronym=ACRONYM, mode="solo",
        repo_shape="standalone", stacks=STACKS, owner=OWNER,
        target=str(target), dry_run=False, no_commit=True, register=False,
    )
    for key, value in fields.items():
        setattr(args, key, value)
    out, err = io.StringIO(), io.StringIO()
    with (
        mock.patch.object(scaffold, "PROJECT_SCHEMA_PATH", schema),
        mock.patch.dict(os.environ, {"PI_CODING_AGENT_DIR": env["PI_CODING_AGENT_DIR"]}),
        contextlib.redirect_stdout(out), contextlib.redirect_stderr(err),
    ):
        rc = scaffold.run_init(args, home)
    return rc, decode_axi(out.getvalue()), err.getvalue()


def _schema_with(root: Path, extra: str, name: str = "fixture-schema.toml") -> Path:
    """A fixture schema: the packaged schema plus the ``extra`` TOML tables."""
    path = root / name
    path.write_text(SCHEMA_PATH.read_text(encoding="utf-8") + extra, encoding="utf-8")
    return path


# ------------------------------------------------------------------ §S1 schema ----


class ProjectSchemaAssetTest(unittest.TestCase):
    """§S1 — ``modelb_axi/project_schema.toml`` declares the registry keys
    (CR-MDB-045 §S4 adds the ninth), each with every §S1 field and legal
    values, and no project value."""

    def test_workflow_orchestrator_is_required_root_and_sub_and_derives_the_mode_value(self):
        """CR-MDB-118 §S1.1/AC1: the loaded schema's entry for WORKFLOW_ORCHESTRATOR is required,
        lives in `.env` at root and sub scope, and its rule drives the derivation:
        ``vidushi-<token>`` solo, ``Mainline-<token>`` multi."""
        by_name = {e["name"]: e for e in scaffold.load_schema(SCHEMA_PATH)}
        self.assertIn(ORCHESTRATOR_KEY, by_name, "§S1.1: the schema declares WORKFLOW_ORCHESTRATOR")
        entry = by_name[ORCHESTRATOR_KEY]
        self.assertEqual((entry.get("required"), entry.get("scope"), entry.get("file")),
                         (True, "root+sub", ".env"), f"§S1.1: got {entry!r}")
        rule = scaffold.DERIVE_RULES[entry["rule"]]
        # MIGRATED at CR-MDB-100 (§S4.3): the rule reads ORCHESTRATION_MODE, with unchanged
        # values; `multi:2` is a value the key's rule accepts.
        self.assertEqual(entry["inputs"], ["ORCHESTRATION_MODE", "PROJECT_TOKEN"],
                         f"CR-MDB-100 §S4.3: got {entry!r}")
        for mode, expected in (("solo", "vidushi-tok"), ("multi:2", "Mainline-tok")):
            with self.subTest(mode=mode):
                values = {"mode": mode, "PROJECT_TOKEN": "tok"}
                values["ORCHESTRATION_MODE"] = values.pop("mode")
                self.assertEqual(rule(*(values[i] for i in entry["inputs"])), expected)


class ProjectSchemaWheelTest(unittest.TestCase):
    """§S1/AC — the schema ships in the wheel (asserted against a genuinely
    built wheel, like test_tooling_detachment's built-wheel check)."""

    def test_built_wheel_ships_the_schema_with_the_registry_keys(self):
        # MIGRATED PIN (CR-MDB-045 C2 RED): was ..._with_the_eight_keys.
        # MIGRATED at CR-MDB-069 C1 RED (§S1): was a skip when the `build` frontend was
        # absent and a build without isolation in this interpreter. It builds through the
        # shared isolated `build_wheel` (`uv build`), which fails, guarded, on a failed build,
        # on more or fewer than one wheel, or when `uv` is absent; it never skips.
        with tempfile.TemporaryDirectory(prefix="r43-wheel-") as outdir:
            wheel = build_wheel(REPO_ROOT, Path(outdir))
            with zipfile.ZipFile(wheel) as archive:
                members = set(archive.namelist())
                self.assertIn(
                    SCHEMA_WHEEL_MEMBER, members,
                    f"§S1/AC: the built wheel {wheel.name} must ship the schema",
                )
                shipped = tomllib.loads(archive.read(SCHEMA_WHEEL_MEMBER).decode("utf-8"))
        tables = [v for v in shipped.values() if isinstance(v, list)]
        self.assertEqual(len(tables), 1)
        # MIGRATED at CR-MDB-118 (VERIFY F2, PRD D6 2026-12-06): presence and absence, never
        # the exact key set.
        shipped_names = {e.get("name") for e in tables[0]}
        self.assertEqual(sorted(SCHEMA_KEYS - shipped_names), [])
        self.assertNotIn(RETIRED_ORCHESTRATOR_KEY, shipped_names)


# ------------------------------------------------------------------ §S2 CLI ----


class ProjectSchemaCliAgreementTest(unittest.TestCase):
    """§S2 — the CLI stays argparse, and the schema and the `init` parser agree."""

    def setUp(self):
        self.assertTrue(SCHEMA_PATH.is_file(), f"§S1: schema absent at {SCHEMA_PATH}")
        self.entries = _schema_table()[1]
        self.parser = _init_parser()
        self.flags = {s for a in self.parser._actions for s in a.option_strings}

    def _declared_flags(self) -> set:
        declared = {e["flag"] for e in self.entries if e.get("source") == "ask"}
        return declared | {e["override"] for e in self.entries if "override" in e}

    def test_every_ask_and_override_flag_exists_on_the_init_parser(self):
        declared = self._declared_flags()
        self.assertEqual(
            declared, set(ASK_FLAGS.values()) | {"--sandesh-project", "--knowledge-category"},
            "§S1: today's five ask flags plus the SANDESH_PROJECT override, and the "
            "KNOWLEDGE_CATEGORY override of CR-MDB-045 §S4 (MIGRATED PIN at CR-MDB-045 "
            "C2 GREEN, orchestrator ruling)",
        )
        self.assertEqual(
            sorted(declared - self.flags), [],
            "§S2: every ask/override flag the schema declares is an `init` flag",
        )
        # Row (was test_every_init_input_a_derive_rule_names_is_an_init_parser_dest)
        with self.subTest(row='derive inputs are parser dests'):
            keys = {e["name"] for e in self.entries}
            dests = {a.dest for a in self.parser._actions}
            inputs = {i for e in self.entries if e.get("source") == "derive"
                      for i in e.get("inputs", []) if i not in keys}
            # MIGRATED at CR-MDB-100 (§S4.3): the mode reaches a derive rule through the key
            # ORCHESTRATION_MODE, never as the init input `mode`.
            self.assertNotIn("mode", inputs)
            # MIGRATED at CR-MDB-082 (§S5.1): `modelb_version` is an init input supplied as
            # modelb_axi.__version__ by no flag, so it is exempt and is never an `init` dest.
            self.assertNotIn("modelb_version", dests, "§S5.1: modelb_version is never a flag")
            self.assertEqual(sorted(inputs - dests - {"modelb_version"}), [],
                             "§S1: an init input is an `init` dest")
        # Row (was test_every_registry_setting_init_flag_is_declared_in_the_schema)
        with self.subTest(row='init flags are declared'):
            registry_flags = self.flags - NON_REGISTRY_INIT_FLAGS
            self.assertIn("--sandesh-project", registry_flags)
            self.assertEqual(
                sorted(registry_flags - self._declared_flags()), [],
                "§S2: an `init` flag that sets a registry key must be declared in the schema",
            )


# ------------------------------------------------------------------ ORCHESTRATION_MODE ----

#: CR-MDB-100 §S4.2: the one message the ``orchestration_mode`` validate rule raises.
MODE_RULE_MESSAGE = "must be solo or multi:<N>"


class OrchestrationModeKeyTest(unittest.TestCase):
    """CR-MDB-100 §S4 (AC3): the orchestration mode is the registry key ``ORCHESTRATION_MODE``,
    asked by ``--mode``, checked by the one validate rule ``orchestration_mode`` before any write
    and named once when missing; ``WORKFLOW_ORCHESTRATOR`` derives from it with unchanged values.
    ``init`` runs in process, sandboxed."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="r100-mode-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.env = _sandbox_env(self.root)
        self.home = Path(self.env["MODELB_HOME"])
        write_install_toml(str(self.home), harnesses=("pi",))

    def test_the_orchestration_mode_rule_accepts_solo_and_multi_n_and_refuses_the_rest(self):
        rule = scaffold.VALIDATE_RULES.get("orchestration_mode")
        if rule is None:
            self.fail("§S4.2: VALIDATE_RULES carries `orchestration_mode`")
        for good in ("solo", "multi:2", "multi:12"):
            with self.subTest(value=good):
                self.assertEqual(rule(good), good)
        for bad in ("multi", "multi:", "multi:x", "Solo", "duo"):
            with self.subTest(value=bad):
                with self.assertRaises(ValueError) as ctx:
                    rule(bad)
                self.assertEqual(str(ctx.exception), MODE_RULE_MESSAGE)
        # Row (was test_the_rule_refuses_a_track_count_below_one_or_not_in_ascii_digits)
        with self.subTest(row='track count'):
            rule = scaffold.VALIDATE_RULES["orchestration_mode"]
            for bad in ("multi:0", "multi:00", "multi:\u0663", "multi:\uff12"):
                with self.subTest(value=bad):
                    with self.assertRaises(ValueError) as ctx:
                        rule(bad)
                    self.assertEqual(str(ctx.exception), MODE_RULE_MESSAGE)

    def test_a_bad_mode_fails_through_the_rule_before_any_write(self):
        target = self.root / "bad-mode"
        rc, axi, err = _run_init_in_process(self.env, self.home, target, mode="duo")
        self.assertEqual((rc, axi.get("ok")), (2, False), f"stderr={err[-600:]!r}")
        self.assertEqual(
            axi.get("warnings"),
            [f"ORCHESTRATION_MODE (--mode): value 'duo' {MODE_RULE_MESSAGE}"],
            "§S4.2: the one check is the key's validate rule, named by its key and flag")
        self.assertFalse(target.exists(), "§S4.2: refused before any write")

    def test_a_missing_mode_is_named_once_in_schema_order(self):
        target = self.root / "no-mode"
        rc, axi, err = _run_init_in_process(self.env, self.home, target, mode=None, owner=None)
        self.assertEqual((rc, axi.get("ok")), (2, False), f"stderr={err[-600:]!r}")
        warnings = axi.get("warnings") or []
        self.assertEqual(
            warnings,
            ["missing required value(s): --mode, --owner (every setup query has a flag; "
             "supply them for a non-interactive run)"],
            "§S4.2: --mode is the ask key's flag, named once, in the schema's order")
        self.assertEqual(" ".join(warnings).count("--mode"), 1)
        self.assertFalse(target.exists(), "refused before anything is written")

    def test_init_writes_the_mode_and_derives_the_orchestrator_from_it(self):
        for mode, orchestrator in (("solo", f"vidushi-{TOKEN}"), ("multi:2", f"Mainline-{TOKEN}")):
            with self.subTest(mode=mode):
                target = self.root / f"proj-{mode.replace(':', '')}"
                rc, axi, err = _run_init_in_process(self.env, self.home, target, mode=mode,
                                                    repo_shape="monorepo:a")
                self.assertEqual((rc, axi.get("ok")), (0, True), f"stderr={err[-600:]!r}")
                for env_path in (target / ".env", target / "a" / ".env"):
                    env = parse_env_file(env_path)
                    self.assertEqual(
                        (env.get("ORCHESTRATION_MODE"), env.get(ORCHESTRATOR_KEY)),
                        (mode, orchestrator), f"§S4.3/§S4.4: {env_path}; env={env!r}")


# ------------------------------------------------------------------ PROJECT_VISIBILITY ----

#: CR-MDB-115 §S1: the registry key recording the project's visibility.
VISIBILITY_KEY = "PROJECT_VISIBILITY"
#: CR-MDB-115 §S1: the one message the ``visibility`` validate rule raises (in the
#: ``orchestration_mode`` rule's form, "must be solo or multi:<N>").
VISIBILITY_RULE_MESSAGE = "must be public or private"


class ProjectVisibilityKeyTest(unittest.TestCase):
    """CR-MDB-115 §S1 (AC1): ``PROJECT_VISIBILITY`` is the optional ask key after
    ``RELEASE_TARGETS`` (``.env``, root scope, ``--visibility``), checked by the validate rule
    ``visibility``, which accepts ``public`` and ``private`` and refuses any other value; ``init``'s
    root ``.env`` carries it after ``RELEASE_TARGETS``, a sub-project's never. ``init`` runs in
    process, sandboxed, its ``PATH`` the gh sandbox's one directory (no origin: no ``gh`` runs)."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="r115-visibility-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.env = _sandbox_env(self.root)
        self.home = Path(self.env["MODELB_HOME"])
        write_install_toml(str(self.home), harnesses=("pi",))
        self.gh_log = self.root / "gh.log"
        self.bin = gh_sandbox_bin(self.root / "bin", gh_log=self.gh_log,
                                  gh_fixture=self.root / "gh.json")

    def init(self, target: Path, **fields):
        with mock.patch.dict(os.environ, {"PATH": str(self.bin), **GIT_ISOLATION_ENV}):
            return _run_init_in_process(self.env, self.home, target, **fields)

    def test_the_visibility_rule_accepts_public_and_private(self):
        rule = scaffold.VALIDATE_RULES.get("visibility")
        if rule is None:
            self.fail("§S1: VALIDATE_RULES carries `visibility`")
        for good in ("public", "private"):
            with self.subTest(value=good):
                self.assertEqual(rule(good), good)
        # Row (was test_the_visibility_rule_refuses_any_other_value)
        with self.subTest(row='any other value'):
            rule = scaffold.VALIDATE_RULES.get("visibility")
            if rule is None:
                self.fail("§S1: VALIDATE_RULES carries `visibility`")
            for bad in ("internal", "PUBLIC", "Private", "", " public", "private ", "pub"):
                with self.subTest(value=bad):
                    with self.assertRaises(ValueError) as ctx:
                        rule(bad)
                    self.assertEqual(str(ctx.exception), VISIBILITY_RULE_MESSAGE)

    def test_init_records_the_key_after_release_targets_in_the_root_env_only(self):
        target = self.root / "proj"
        rc, axi, err = self.init(target, repo_shape="monorepo:a")
        self.assertEqual((rc, axi.get("ok")), (0, True), f"stderr={err[-600:]!r}")
        text = (target / ".env").read_text(encoding="utf-8")
        self.assertEqual(_key_lines(text, VISIBILITY_KEY), [f"{VISIBILITY_KEY}=private\n"],
                         f"§S2: no origin, no flag: private; .env={text!r}")
        self.assertEqual(_line_before(text, VISIBILITY_KEY), "RELEASE_TARGETS=",
                         f"§S1/AC1: after RELEASE_TARGETS; .env={text!r}")
        sub = (target / "a" / ".env").read_text(encoding="utf-8")
        self.assertEqual(_key_lines(sub, VISIBILITY_KEY), [],
                         f"§S1: scope root, so a sub-project's .env never carries it; {sub!r}")
        self.assertFalse(self.gh_log.exists(), "§S1: no origin, so no gh runs")

    def test_init_records_the_flags_value(self):
        for value in ("public", "private"):
            with self.subTest(visibility=value):
                target = self.root / f"proj-{value}"
                rc, axi, err = self.init(target, visibility=value)
                self.assertEqual((rc, axi.get("ok")), (0, True), f"stderr={err[-600:]!r}")
                text = (target / ".env").read_text(encoding="utf-8")
                self.assertEqual(_key_lines(text, VISIBILITY_KEY), [f"{VISIBILITY_KEY}={value}\n"])
                self.assertEqual(_line_before(text, VISIBILITY_KEY), "RELEASE_TARGETS=")

    def test_a_bad_flag_fails_through_the_rule_before_any_write(self):
        target = self.root / "bad-visibility"
        rc, axi, err = self.init(target, visibility="internal")
        self.assertEqual((rc, axi.get("ok")), (2, False), f"stderr={err[-600:]!r}")
        self.assertEqual(
            axi.get("warnings"),
            [f"{VISIBILITY_KEY} (--visibility): value 'internal' {VISIBILITY_RULE_MESSAGE}"],
            "§S1: the key's validate rule, named by its key and flag")
        self.assertFalse(target.exists(), "§S1: refused before any write")
        self.assertFalse(self.gh_log.exists(), "§S1: the flag wins, so no gh runs")
        # Row (was test_an_empty_flag_fails_through_the_rule_and_is_not_taken_as_absent)
        with self.subTest(row='empty flag'):
            target = self.root / "empty-visibility"
            rc, axi, err = self.init(target, visibility="")
            self.assertEqual((rc, axi.get("ok")), (2, False), f"stderr={err[-600:]!r}")
            self.assertEqual(
                axi.get("warnings"),
                [f"{VISIBILITY_KEY} (--visibility): value '' {VISIBILITY_RULE_MESSAGE}"],
                "§S1: a given empty value is refused by the rule, as release-workflow and "
                "migrate refuse it")
            self.assertFalse(target.exists(), "§S1: refused before any write")


# ------------------------------------------------------------------ PRODUCTION_BRANCH ----


class ProductionBranchKeyTest(unittest.TestCase):
    """CR-MDB-123 §S3.1 (AC3; R3): ``PRODUCTION_BRANCH`` is a schema row of the root ``.env``,
    derived (git flow's production branch, else ``main`` with no ``master``, else ``master``);
    ``init`` into a new directory records ``master`` in the root ``.env`` before
    ``MODELB_VERSION``, and a sub-project's ``.env`` never carries it. ``init`` runs in process,
    sandboxed, git's global and system configuration excluded."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="r123-branch-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.env = _sandbox_env(self.root)
        self.home = Path(self.env["MODELB_HOME"])
        write_install_toml(str(self.home), harnesses=("pi",))

    def test_init_records_master_in_a_new_directorys_root_env_only(self):
        target = self.root / "proj"
        with mock.patch.dict(os.environ, GIT_ISOLATION_ENV):
            rc, axi, err = _run_init_in_process(self.env, self.home, target,
                                                repo_shape="monorepo:a")
        self.assertEqual((rc, axi.get("ok")), (0, True), f"stderr={err[-600:]!r}")
        text = (target / ".env").read_text(encoding="utf-8")
        self.assertEqual(_key_lines(text, PRODUCTION_BRANCH_KEY),
                         [f"{PRODUCTION_BRANCH_KEY}=master\n"],
                         f"§S3.1: nothing to derive from, so master; .env={text!r}")
        self.assertEqual(text.splitlines()[-1], f"MODELB_VERSION={modelb_axi.__version__}",
                         "CR-MDB-082 §S5.2: the version stays the last line")
        sub = (target / "a" / ".env").read_text(encoding="utf-8")
        self.assertEqual(_key_lines(sub, PRODUCTION_BRANCH_KEY), [],
                         f"§S3.1: scope root, so a sub-project's .env never carries it; {sub!r}")


class ModelbVersionKeyTest(unittest.TestCase):
    """CR-MDB-082 §S5.1/§S5.2 (AC5): ``MODELB_VERSION`` is the schema's last row, derived at root
    scope from the init input ``modelb_version`` (``modelb_axi.__version__``, never a flag), and
    ``init`` ends the root ``.env`` with it; a sub-project's ``.env`` carries none. ``init``
    runs in process, sandboxed."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="r082-version-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.env = _sandbox_env(self.root)
        self.home = Path(self.env["MODELB_HOME"])
        write_install_toml(str(self.home), harnesses=("pi",))

    def test_init_ends_the_root_env_with_the_version_and_no_sub_project_carries_it(self):
        target = self.root / "proj"
        rc, axi, err = _run_init_in_process(self.env, self.home, target, repo_shape="monorepo:a")
        self.assertEqual((rc, axi.get("ok")), (0, True), f"stderr={err[-600:]!r}")
        root_env = (target / ".env").read_text(encoding="utf-8")
        self.assertEqual(root_env.splitlines(keepends=True)[-1],
                         f"MODELB_VERSION={modelb_axi.__version__}\n",
                         f"§S5.2: the root .env ends with the version; .env={root_env!r}")
        self.assertEqual(_key_lines(root_env, "MODELB_VERSION"),
                         [f"MODELB_VERSION={modelb_axi.__version__}\n"], "exactly one line")
        sub_env = (target / "a" / ".env").read_text(encoding="utf-8")
        self.assertEqual(_key_lines(sub_env, "MODELB_VERSION"), [],
                         f"§S5.2: a sub-project's .env never carries it; {sub_env!r}")


# ------------------------------------------------------------------ §S2 byte-identity ----


class _Shared:
    """Holder: the loader collects only module-level TestCase classes, so
    the shared base below runs only through its configured subclasses."""

    class InitAgainstToday(unittest.TestCase):
        """One sandboxed `init` per configuration, compared with today's output for
        the same inputs: only the four §S2 differences may appear."""

        MODE = "solo"
        SHAPE = "standalone"
        SUBS: tuple = ()
        LABEL = "vidushi-myproj"

        @classmethod
        def setUpClass(cls):
            cls._root = Path(tempfile.mkdtemp(prefix="r43-diff-"))
            cls._target = cls._root / "proj"
            # The init's date before and after it, so a run that crosses midnight still matches.
            before = datetime.date.today().isoformat()
            cls._result = _init(cls._root, cls._target, mode=cls.MODE, shape=cls.SHAPE)
            cls._init_days = sorted({before, datetime.date.today().isoformat()})
            home = cls._root / "mbhome"
            scratch = cls._root / "reference"
            scratch.mkdir()
            # Same HOME as the init subprocess: the policy reads Path.home().
            with mock.patch.dict(os.environ, {"HOME": str(cls._root / "home")}):
                cls._reference = _reference_other_files(home, cls.MODE, scratch)

        @classmethod
        def tearDownClass(cls):
            shutil.rmtree(cls._root, ignore_errors=True)

        def _read(self, rel: str) -> str:
            path = self._target / rel
            self.assertTrue(
                path.is_file(),
                f"{rel} not emitted; init exit={self._result.returncode} "
                f"stderr={self._result.stderr[-800:]!r}",
            )
            return path.read_text(encoding="utf-8")

        def test_root_env_is_todays_plus_sandesh_project_and_the_project_key(self):
            # MIGRATED at CR-MDB-047 C1 RED (§S2): the root .env also carries
            # SANDESH_ADDRESS, derived from SANDESH_PROJECT.
            text = self._read(".env")
            self.assertEqual(_key_lines(text, "SANDESH_ADDRESS"), [ADDRESS_LINE],
                             f"CR-MDB-047 §S2: the Mainline address; .env={text!r}")
            self.assertEqual(
                _key_lines(text, "SANDESH_PROJECT"), [f"SANDESH_PROJECT={DERIVED_SANDESH}\n"],
                f"§S2/AC: SANDESH_PROJECT defaults to PROJECT_NAME without whitespace; .env={text!r}",
            )
            self.assertEqual(
                _key_lines(text, "CRUCIBLE_PROJECT_KEY"), ["CRUCIBLE_PROJECT_KEY=\n"],
                f"§S2/AC: CRUCIBLE_PROJECT_KEY= is rendered empty in the root .env; .env={text!r}",
            )
            # MIGRATED at CR-MDB-088 (§S1.2): the fixture records no lean-ctx verdict, and the
            # root .env carries the derived KNOWLEDGE_CATEGORY all the same.
            self.assertEqual(_key_lines(text, "KNOWLEDGE_CATEGORY"), [KNOWLEDGE_LINE],
                             f"CR-MDB-088 §S1: the derived category; .env={text!r}")
            # MIGRATED at CR-MDB-118 (§S1.2): the orchestrator key is WORKFLOW_ORCHESTRATOR, with
            # the mode's derived value, and the retired key is absent; checked by presence and
            # absence and left out of the golden comparison.
            self.assertEqual(_key_lines(text, ORCHESTRATOR_KEY),
                             [f"{ORCHESTRATOR_KEY}={self.LABEL}\n"],
                             f"CR-MDB-118 §S1.2: the mode's orchestrator; .env={text!r}")
            self.assertNotIn(RETIRED_ORCHESTRATOR_KEY, text,
                             f"CR-MDB-118 §S1.2: no .env carries the old key; .env={text!r}")
            # MIGRATED at CR-MDB-100 (§S4.4): the golden carries ORCHESTRATION_MODE=<mode>, and
            # it is the line directly before WORKFLOW_ORCHESTRATOR.
            # MIGRATED at CR-MDB-123 (§S3): PRODUCTION_BRANCH, whose place the spec leaves open, is
            # left out of the golden; ProductionBranchKeyTest checks its line and value.
            self.assertEqual(
                _without_keys(text, "SANDESH_PROJECT", "CRUCIBLE_PROJECT_KEY", "SANDESH_ADDRESS",
                              "KNOWLEDGE_CATEGORY", ORCHESTRATOR_KEY, PRODUCTION_BRANCH_KEY),
                _golden_env(with_stacks=True, mode=self.MODE),
                "§S2/AC: every other root .env line is today's, in today's order",
            )
            self.assertEqual(_line_before(text, ORCHESTRATOR_KEY), f"ORCHESTRATION_MODE={self.MODE}",
                             f"CR-MDB-100 §S4.1: placed before {ORCHESTRATOR_KEY}; .env={text!r}")

        def test_env_local_carries_no_schema_key(self):
            text = self._read(".env.local")
            self.assertEqual(
                parse_env_file(self._target / ".env.local"), {},
                f"§S2/AC: CRUCIBLE_PROJECT_KEY moved out of .env.local, which holds no "
                f"schema key today; .env.local={text!r}",
            )
            # Row (was test_env_local_does_not_send_the_crucible_key_there): §S2 defect: the key
            # lives in `.env`; the overlay's comment must not tell the user to fill a Crucible
            # project key into `.env.local`.
            with self.subTest(row='no crucible key'):
                text = self._read(".env.local")
                lines = text.splitlines()
                self.assertEqual(
                    [line for line in lines
                     if any(key in line for key in SCHEMA_KEYS)], [],
                    f"§S2: .env.local names no schema key, commented or not; {text!r}",
                )
                self.assertEqual(
                    [line for line in lines if _ENV_LOCAL_KEY_HINT_RE.search(line)], [],
                    f"§S2: CRUCIBLE_PROJECT_KEY is filled in .env, so .env.local's comment "
                    f"must not mention Crucible registration or the project key; {text!r}",
                )

        def test_every_other_emitted_file_is_byte_identical_to_today(self):
            """Regression pin (passes before GREEN): guards the AC's 'exactly these
            differences' against a schema-driven rewrite leaking into files that
            carry no registry key.

            MIGRATED PIN (CR-MDB-045 C2 RED): this fixture's ``install.toml``
            records no lean-ctx verdict, so the agents under ``.pi/agents/`` are
            rendered for Pi's built-in tools (CR-MDB-045 §S8) and are pinned by
            tests.test_project_tools_setup; they are no longer today's bytes."""
            # MIGRATED (CR-MDB-060 §S3.1): no docs/memory/INDEX.md — init writes no docs/memory/.
            literal = {
                # CR-MDB-048 §S2: the specs' directory exists through an empty .gitkeep.
                "docs/changes/.gitkeep": b"",
            }
            for sub in self.SUBS:
                literal[f"{sub}/AGENTS.md"] = _golden_sub_agents_md(sub).encode("utf-8")
            # MIGRATED at CR-MDB-094 (§S5): the policy is today's render for init's target root,
            # under the same HOME as the init subprocess.
            with mock.patch.dict(os.environ, {"HOME": str(self._root / "home")}):
                literal[str(_permission_policy.PROJECT_POLICY_RELPATH)] = (
                    _permission_policy.render_policy(self._target, lean_ctx=False).encode("utf-8"))
            agents_prefix = f"{Path('.pi') / 'agents'}/"
            reference = {rel: data for rel, data in self._reference.items()
                         if not rel.startswith(agents_prefix)}
            for rel, expected in {**reference, **literal}.items():
                with self.subTest(file=rel):
                    path = self._target / rel
                    self.assertTrue(path.is_file(), f"{rel} not emitted")
                    self.assertEqual(path.read_bytes(), expected, f"{rel} differs from today")

        def test_gitignore_differs_only_in_its_description_of_env_local(self):
            """MIGRATED PIN (C4 FIX F7, amended AC2): `.gitignore` was pinned
            byte-identical; its `.env.local` comment may now change, and must no
            longer call `.env.local` a registry file."""
            # MIGRATED at CR-MDB-094 (§S1.4): `.gitignore` now ends with the managed block, and
            # its comments may change (the `.pi/` comment is replaced); before the block, its
            # pattern lines are today's, in order, and the comment above `.env.local` is checked.
            text = self._read(".gitignore")
            block = gitignore_block()
            self.assertTrue(text.endswith(block), f"CR-MDB-094 §S1.4: .gitignore={text!r}")
            actual = text[: -len(block)].splitlines(keepends=True)

            def patterns(lines):
                return [ln for ln in lines if ln.strip() and not ln.startswith("#")]

            golden = GOLDEN_GITIGNORE.splitlines(keepends=True)
            self.assertEqual(patterns(actual), patterns(golden),
                             "AC2: every other .gitignore pattern line is today's")
            index = actual.index(".env.local\n") - 1
            comment = actual[index]
            self.assertTrue(comment.startswith("# "), comment)
            self.assertNotRegex(
                comment, re.compile("registry", re.IGNORECASE),
                "AC2/§S2: `.env.local` is not a registry file; the .gitignore "
                f"comment must not describe it as one; got {comment!r}")

        def test_the_emitted_file_set_is_todays(self):
            """Regression pin (passes before GREEN): no file added or dropped."""
            # MIGRATED at CR-MDB-047 C1 RED (§S2): an `.envrc` beside every `.env`.
            # MIGRATED at CR-MDB-048 C2 RED (§S2): `docs/changes/.gitkeep`, not the queue README.
            # MIGRATED at CR-MDB-057 C1 RED (§S2): one `crucible.toml`, at the root only.
            expected = set(self._reference) | {
                ".env", ".env.local", ".gitignore", "AGENTS.md",
                # MIGRATED (CR-MDB-060 §S3.1): no `docs/memory/INDEX.md` (nor any template copy).
                "docs/changes/.gitkeep", ".envrc", "crucible.toml",
                # MIGRATED at CR-MDB-058 C3 RED (§S5): one `CHANGELOG.md`, at the root only.
                "CHANGELOG.md",
                # MIGRATED at CR-MDB-103 (§S2.2): the project's one general-purpose definition.
                ".pi/agents/general-purpose.md",
                # MIGRATED at CR-MDB-119 (§S2/AC6): python's `scope-probing` stack skill.
                SCOPE_PROBING_SKILL_REL,
            }
            # MIGRATED at CR-MDB-068 C2 RED (§S5): the reference now holds the three release files
            # (`.github/workflows/release.yml` and its two scripts), at the root only.
            for sub in self.SUBS:
                expected |= {f"{sub}/.env", f"{sub}/AGENTS.md", f"{sub}/.envrc"}
            # MIGRATED at CR-MDB-120 (§S2.1): init also renders the stack's per-project bundles;
            # they are filtered out of the pin and the python report bundle checked present.
            emitted = _emitted_files(self._target)
            self.assertIn(_policy_pins.PYTHON_BUNDLE_REL, emitted,
                          "CR-MDB-120 §S2.1: the python report bundle")
            # MIGRATED at CR-MDB-103 (§S4.3, VERIFY F1; the user's ruling 2026-12-08: the set init
            # writes is an output, asserted exactly): the exact emitted set is restored, with the
            # general-purpose file in it.
            self.assertEqual(set(without_project_bundles(emitted)), expected)


class SoloStandaloneInitAgainstTodayTest(_Shared.InitAgainstToday):
    pass


class MultiStandaloneInitAgainstTodayTest(_Shared.InitAgainstToday):
    MODE = "multi:2"
    LABEL = "Mainline-myproj"


class SoloMonorepoInitAgainstTodayTest(_Shared.InitAgainstToday):
    SHAPE = "monorepo:a,b"
    SUBS = ("a", "b")

    def test_sub_project_envs_are_todays_plus_keys_scoped_to_sub_projects(self):
        self.assertTrue(SCHEMA_PATH.is_file(), f"§S1: schema absent at {SCHEMA_PATH}")
        scope = _entries_by_name()["SANDESH_PROJECT"]["scope"]
        expected_sandesh = [f"SANDESH_PROJECT={DERIVED_SANDESH}\n"] if scope == "root+sub" else []
        for sub in self.SUBS:
            with self.subTest(sub=sub):
                text = self._read(f"{sub}/.env")
                self.assertEqual(_key_lines(text, "SANDESH_PROJECT"), expected_sandesh,
                                 f"§S2: SANDESH_PROJECT per its scope ({scope}); {sub}/.env={text!r}")
                self.assertEqual(_key_lines(text, "CRUCIBLE_PROJECT_KEY"), [],
                                 "§S1: the project key is root-scoped")
                self.assertEqual(_key_lines(text, "SANDESH_ADDRESS"), [ADDRESS_LINE],
                                 f"CR-MDB-047 §S2: the sub-project's address; {sub}/.env={text!r}")
                # MIGRATED at CR-MDB-088 (§S1.2): the sub .env carries the key, as the root does.
                self.assertEqual(_key_lines(text, "KNOWLEDGE_CATEGORY"), [KNOWLEDGE_LINE],
                                 f"CR-MDB-088 §S1: the sub-project's category; {sub}/.env={text!r}")
                # MIGRATED at CR-MDB-118 (§S1.2): the sub .env carries the root's orchestrator
                # under WORKFLOW_ORCHESTRATOR and never the retired key (presence and absence).
                self.assertEqual(_key_lines(text, ORCHESTRATOR_KEY),
                                 [f"{ORCHESTRATOR_KEY}={self.LABEL}\n"],
                                 f"CR-MDB-118 §S1.2: the root's orchestrator; {sub}/.env={text!r}")
                self.assertNotIn(RETIRED_ORCHESTRATOR_KEY, text,
                                 f"CR-MDB-118 §S1.2: no .env carries the old key; {text!r}")
                # MIGRATED at CR-MDB-100 (§S4.1, §S4.4): the sub .env carries ORCHESTRATION_MODE
                # (scope root+sub), directly before WORKFLOW_ORCHESTRATOR.
                self.assertEqual(_without_keys(text, "SANDESH_PROJECT", "SANDESH_ADDRESS",
                                               "KNOWLEDGE_CATEGORY", ORCHESTRATOR_KEY),
                                 _golden_env(with_stacks=False, mode=self.MODE))
                self.assertEqual(_line_before(text, ORCHESTRATOR_KEY),
                                 f"ORCHESTRATION_MODE={self.MODE}", f"{sub}/.env={text!r}")


# ------------------------------------------------------------------ SANDESH_PROJECT ----


class SandeshProjectInitTest(unittest.TestCase):
    """§S2/AC — SANDESH_PROJECT defaults, overrides, is validated before any
    write, and is shown by --dry-run."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="r43-sandesh-"))
        self.target = self.root / "proj"

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _axi(self, result) -> dict:
        axi = decode_axi(result.stdout)
        self.assertEqual(axi.get("verb"), "init",
                         f"no init envelope: rc={result.returncode} stdout={result.stdout!r} "
                         f"stderr={result.stderr[-600:]!r}")
        return axi

    def test_dry_run_reports_the_derived_value_with_all_whitespace_removed(self):
        # MIGRATED PIN (C4 FIX F8): the name was "My Big\tProject"; a tab is a
        # control character, which no rendered value may now carry ("Values",
        # §S2). A no-break space and a doubled space keep "all whitespace".
        self.target.mkdir()
        result = _init(self.root, self.target, "--dry-run", name="My  Big\u00a0Project")
        axi = self._axi(result)
        self.assertIs(axi.get("ok"), True, f"got {axi!r}")
        self.assertEqual(_registry_value_in(axi, "SANDESH_PROJECT"), "MyBigProject",
                         f"§S2/AC: --dry-run shows SANDESH_PROJECT; got {axi!r}")
        self.assertEqual(os.listdir(self.target), [], "--dry-run writes nothing")
        # Row (was test_dry_run_reports_the_override)
        with self.subTest(row='dry run override'):
            target = self.root / "proj-override"  # a fresh directory for this row
            target.mkdir()
            result = _init(self.root, target, "--dry-run", "--sandesh-project", "Foo_Bar")
            axi = self._axi(result)
            self.assertIs(axi.get("ok"), True, f"got {axi!r}")
            self.assertEqual(_registry_value_in(axi, "SANDESH_PROJECT"), "Foo_Bar", f"got {axi!r}")
            self.assertEqual(os.listdir(target), [])

    def test_override_is_rendered_into_the_env_instead_of_the_derived_value(self):
        result = _init(self.root, self.target, "--sandesh-project", "Foo_Bar")
        self.assertEqual(result.returncode, 0, f"stderr={result.stderr[-800:]!r}")
        text = (self.target / ".env").read_text(encoding="utf-8")
        self.assertEqual(_key_lines(text, "SANDESH_PROJECT"), ["SANDESH_PROJECT=Foo_Bar\n"],
                         f"§S2/AC: --sandesh-project overrides; .env={text!r}")

    def test_whitespace_override_is_refused_before_anything_is_written(self):
        result = _init(self.root, self.target, "--sandesh-project", "a b")
        self.assertNotEqual(result.returncode, 0, f"stdout={result.stdout!r}")
        axi = self._axi(result)
        self.assertIs(axi.get("ok"), False, f"got {axi!r}")
        warnings = " ".join(str(w) for w in axi.get("warnings", []))
        self.assertTrue(
            "SANDESH_PROJECT" in warnings or "--sandesh-project" in warnings,
            f"§S2: the refusal names the key or its flag; warnings={warnings!r}",
        )
        self.assertTrue(
            not self.target.exists() or not any(self.target.iterdir()),
            f"§S2/AC: refused before anything is written; found "
            f"{sorted(os.listdir(self.target)) if self.target.exists() else []}",
        )


# ------------------------------------------------------------------ Crucible client ----


class CrucibleKeySetupNoticeTest(unittest.TestCase):
    """§S2/AC (C4 FIX F2) — `init`'s stderr summary and its envelope say
    that CRUCIBLE_PROJECT_KEY is empty until the project is registered in
    Crucible and must be filled in `.env` before any Crucible client call."""

    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp(prefix="r43-keynote-"))
        cls.real = _init(cls.root, cls.root / "proj")
        (cls.root / "dry").mkdir()
        cls.dry = _init(cls.root, cls.root / "dry", "--dry-run")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)

    def _check(self, result):
        self.assertEqual(result.returncode, 0, f"stderr={result.stderr[-800:]!r}")
        axi = decode_axi(result.stdout)
        self.assertIs(axi.get("ok"), True, f"got {axi!r}")
        required = axi.get("setup_required")
        self.assertIsInstance(required, list, f"§S2: envelope field setup_required; got {axi!r}")
        rows = [r for r in (required or []) if isinstance(r, dict) and r.get("key") == "CRUCIBLE_PROJECT_KEY"]
        self.assertEqual(len(rows), 1, f"setup_required={required!r}")
        self.assertEqual(rows[0].get("file"), ".env", f"the key is filled in .env; got {rows[0]!r}")
        note = str(rows[0].get("note", ""))
        for word in ("Crucible", "regist", ".env"):
            self.assertIn(word, note, f"the envelope note says {word!r}; got {note!r}")
        lines = [line for line in result.stderr.splitlines() if "CRUCIBLE_PROJECT_KEY" in line]
        self.assertEqual(len(lines), 1, f"one stderr summary line names the key; stderr={result.stderr!r}")
        for word in ("empty", "Crucible", "regist", ".env"):
            self.assertIn(word, lines[0], f"the stderr summary says {word!r}; got {lines[0]!r}")
        self.assertEqual([w for w in axi.get("warnings", []) if "CRUCIBLE_PROJECT_KEY" in str(w)],
                         [], "a setup notice is not a warning")

    def test_a_real_init_reports_the_key_to_fill(self):
        self._check(self.real)
        # Row (was test_a_dry_run_reports_the_key_to_fill)
        with self.subTest(row='dry run'):
            self._check(self.dry)


class RenderedValueHygieneTest(unittest.TestCase):
    """§S2 "Values" (C4 FIX F8) — no rendered value carries a control
    character, and SANDESH_PROJECT matches Sandesh's own rule, ``[A-Za-z][A-Za-z0-9_]*``
    (MIGRATED at CR-MDB-123 §S1: was letters, digits, `_`, `-`, `.`); each refusal happens
    before anything is written."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="r43-values-"))
        self.env = _sandbox_env(self.root)
        self.home = Path(self.env["MODELB_HOME"])
        write_install_toml(str(self.home), harnesses=("pi",))

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _refused(self, key: str, **fields) -> str:
        target = self.root / f"t{len(os.listdir(self.root))}"
        rc, axi, err = _run_init_in_process(self.env, self.home, target, **fields)
        self.assertEqual((rc, axi.get("ok")), (2, False), f"{fields!r}: stderr={err[-600:]!r}")
        warnings = " ".join(str(w) for w in axi.get("warnings", []))
        self.assertIn(key, warnings, f"the refusal names {key}; warnings={warnings!r}")
        self.assertFalse(target.exists(), f"{fields!r}: refused before anything is written")
        return warnings

    def test_a_control_character_in_any_asked_value_is_refused(self):
        for dest, key, value in (
            ("name", "PROJECT_NAME", "My\nProject"),
            ("owner", "REPO_OWNER", "tes\tter"),
            ("acronym", "PROJECT_ACRONYM", "MY\x1bP"),
            ("token", "PROJECT_TOKEN", "my\x7fproj"),
            ("name", "PROJECT_NAME", "My\rProject"),
        ):
            with self.subTest(key=key, value=value):
                self._refused(key, **{dest: value})

    def test_a_hyphenated_name_derives_the_sandesh_id_without_the_hyphen(self):
        # CR-MDB-123 §S1 / AC1: the default is the name with every character outside
        # [A-Za-z0-9_] removed, so `SoL-Pi` records the id Sandesh accepts.
        target = self.root / "sol-pi"
        rc, axi, err = _run_init_in_process(self.env, self.home, target, name="SoL-Pi")
        self.assertEqual((rc, axi.get("ok")), (0, True), f"stderr={err[-800:]!r}")
        env = parse_env_file(target / ".env")
        self.assertEqual((env.get("SANDESH_PROJECT"), env.get("SANDESH_ADDRESS")),
                         ("SoLPi", "Mainline - SoLPi"), f".env={env!r}")
        self.assertEqual(env.get("PROJECT_NAME"), "SoL-Pi", "the name itself is kept")

    def test_an_explicit_sandesh_id_outside_sandeshs_rule_is_refused_naming_the_rule(self):
        # CR-MDB-123 §S1 / AC1: `-` and `.`, a leading `_` and a leading digit are refused
        # before the first write, by Sandesh's own rule.
        for value in ("SoL-Pi", "Sol.Pi", "_abc", "1abc"):
            with self.subTest(value=value):
                warnings = self._refused("SANDESH_PROJECT", sandesh_project=value)
                self.assertIn("[A-Za-z][A-Za-z0-9_]*", warnings,
                              f"§S1: the refusal states the rule; warnings={warnings!r}")
        # Row (was test_an_illegal_sandesh_project_character_is_refused)
        with self.subTest(row='illegal character'):
            for value in ("a=b", "a#b", 'a"b', "a'b", "a\u200bb", "a/b", "a\nb"):
                with self.subTest(value=value):
                    self._refused("SANDESH_PROJECT", sandesh_project=value)
        # Row (was test_legal_values_still_render)
        with self.subTest(row='legal values render'):
            # MIGRATED at CR-MDB-123 (§S1): the explicit id was "Foo.Bar-1_x", which Sandesh's rule
            # refuses; the legal value keeps the letters, digits and underscores.
            target = self.root / "ok"
            rc, axi, err = _run_init_in_process(
                self.env, self.home, target, sandesh_project="Foo_Bar1_x")
            self.assertEqual(rc, 0, f"stderr={err[-800:]!r}")
            self.assertEqual(parse_env_file(target / ".env").get("SANDESH_PROJECT"), "Foo_Bar1_x")
            target = self.root / "derived"
            rc, axi, err = _run_init_in_process(self.env, self.home, target)
            self.assertEqual(rc, 0, f"stderr={err[-800:]!r}")
            self.assertEqual(parse_env_file(target / ".env").get("SANDESH_PROJECT"), DERIVED_SANDESH)

    def test_a_default_sandesh_id_that_is_empty_or_starts_with_a_digit_is_refused(self):
        # CR-MDB-123 §S1 / AC1: `1st-proj` defaults to `1stproj`, `---` to the empty id; each
        # is refused before the first write, naming --sandesh-project.
        for name in ("1st-proj", "---"):
            with self.subTest(name=name):
                warnings = self._refused("SANDESH_PROJECT", name=name)
                self.assertIn("--sandesh-project", warnings,
                              f"§S1: the refusal names the override; warnings={warnings!r}")
        # Row (was test_a_derived_sandesh_project_with_an_illegal_character_suggests_the_override)
        with self.subTest(row='derived illegal character'):
            # MIGRATED at CR-MDB-123 (§S1): the name was "My#Project", whose default now drops
            # the `#` and derives the valid "MyProject"; a default that starts with a digit is the
            # derived value still refused, and the refusal still names the flag and the name.
            warnings = self._refused("SANDESH_PROJECT", name="1st#Project")
            self.assertIn("--sandesh-project", warnings)
            self.assertIn("1st#Project", warnings)


class _StubCrucible(http.server.BaseHTTPRequestHandler):
    """Answers every request with an empty plan list; records each request's method and path."""

    seen: list = []

    def _answer(self):
        type(self).seen.append((self.command, self.path))
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        body = json.dumps({"ok": True, "plans": []}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _answer  # noqa: N815 -- http.server's names

    def log_message(self, format, *args):  # noqa: A002 -- the base's name
        pass


class CrucibleClientResolvesScaffoldedKeyTest(unittest.TestCase):
    """§S2/AC — once its key is filled in `.env`, a freshly scaffolded project
    resolves through Crucible's installed client, out of process: the client's
    read-only `status` verb against an in-test stub server on an ephemeral port.

    MIGRATED at CR-MDB-057 C1 RED (§S1): a 0.3.0 client takes its board from
    `[client] url` in the first `crucible.toml` that exists and parses, the
    project's first, and no longer from an environment variable; the test writes
    the stub's url into the scaffolded project's own `crucible.toml` and names the
    project with `--project-dir`, so no request leaves for any other board."""

    FILLED_KEY = "r43-stub-project-key"

    def setUp(self):
        self.client, reason = installed_crucible_file("python")
        if self.client is None:
            self.skipTest(reason)
        self.root = Path(tempfile.mkdtemp(prefix="r43-crucible-"))
        _StubCrucible.seen = []
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _StubCrucible)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        shutil.rmtree(self.root, ignore_errors=True)

    def test_filled_env_key_resolves_through_the_installed_client(self):
        target = self.root / "proj"
        result = _init(self.root, target)
        self.assertEqual(result.returncode, 0, f"init failed: {result.stderr[-800:]!r}")
        env_path = target / ".env"
        # Fill the key the way the setup task says: in `.env`, on its empty line.
        env_path.write_text(
            env_path.read_text(encoding="utf-8").replace(
                "CRUCIBLE_PROJECT_KEY=\n", f"CRUCIBLE_PROJECT_KEY={self.FILLED_KEY}\n"),
            encoding="utf-8",
        )
        env = dict(os.environ)
        env.pop("PY_CRUCIBLE_PROJECT_DIR", None)
        env.update(HOME=str(self.root / "home"))
        # The board is project configuration: `[client] url` in the project's own
        # crucible.toml (appended to the one init writes, else a new file).
        stub_url = f"http://127.0.0.1:{self.server.server_address[1]}"
        toml_path = target / "crucible.toml"
        existing = toml_path.read_text(encoding="utf-8") if toml_path.is_file() else ""
        if existing and not existing.endswith("\n"):
            existing += "\n"
        toml_path.write_text(existing + f'\n[client]\nurl = "{stub_url}"\n', encoding="utf-8")
        self.assertEqual(tomllib.loads(toml_path.read_text(encoding="utf-8"))["client"]["url"],
                         stub_url, "the project's crucible.toml parses and names the stub")
        run = subprocess.run(
            [sys.executable, str(self.client), "status", "--project-dir", str(target)],
            capture_output=True, text=True, env=env, cwd=str(target), timeout=60,
        )
        self.assertNotIn(
            "CRUCIBLE_PROJECT_KEY not found", run.stderr,
            "§S2/AC: Crucible's client reads the key from <project>/.env only; "
            f"the scaffold must put it there. client stderr={run.stderr[-400:]!r}",
        )
        self.assertEqual(run.returncode, 0, f"stdout={run.stdout[-400:]!r} stderr={run.stderr[-400:]!r}")
        paths = [path for _method, path in _StubCrucible.seen]
        self.assertTrue(
            any(p.startswith(f"/api/v2/projects/{self.FILLED_KEY}/plans") for p in paths),
            f"the client reached the stub with the filled project key; stub saw {paths!r}")
        self.assertEqual(
            [p for p in paths if "/projects/" in p
             and not p.startswith(f"/api/v2/projects/{self.FILLED_KEY}/")], [],
            "every project-scoped request names the filled key")


# ------------------------------------------------------------------ extensibility ----


class FixtureSchemaExtensibilityTest(unittest.TestCase):
    """§S2/AC — adding an entry to a fixture schema alone makes `init` require
    or derive, validate and render it (the generator fed the fixture through
    ``scaffold.PROJECT_SCHEMA_PATH``; run in process, since a fixture's ask
    flag has no parser flag and the args carry its dest directly)."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="r43-fixture-"))
        self.env = _sandbox_env(self.root)
        self.home = Path(self.env["MODELB_HOME"])
        write_install_toml(str(self.home), harnesses=("pi",))
        self.assertTrue(SCHEMA_PATH.is_file(), f"§S1: schema absent at {SCHEMA_PATH}")
        self.assertTrue(hasattr(scaffold, "PROJECT_SCHEMA_PATH"),
                        "§S2 seam: scaffold.PROJECT_SCHEMA_PATH")
        self.table, _ = _schema_table()
        sandesh = _entries_by_name()["SANDESH_PROJECT"]
        self.derive_rule, self.no_space = sandesh["rule"], sandesh["validate"]

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _fixture(self, *, rule=None, validate=None) -> Path:
        extra = (
            f"\n[[{self.table}]]\n"
            'name = "TEAM_LEAD"\n'
            'description = "fixture: an asked key"\n'
            "required = true\n"
            'file = ".env"\n'
            'scope = "root"\n'
            'source = "ask"\n'
            'flag = "--team-lead"\n'
            f'validate = "{validate or self.no_space}"\n'
            'readers = ["fixture"]\n'
            f"\n[[{self.table}]]\n"
            'name = "TEAM_CHANNEL"\n'
            'description = "fixture: a derived key"\n'
            "required = true\n"
            'file = ".env"\n'
            'scope = "root+sub"\n'
            'source = "derive"\n'
            f'rule = "{rule or self.derive_rule}"\n'
            'inputs = ["PROJECT_NAME"]\n'
            f'validate = "{self.no_space}"\n'
            'readers = ["fixture"]\n'
        )
        path = self.root / "fixture-schema.toml"
        path.write_text(SCHEMA_PATH.read_text(encoding="utf-8") + extra, encoding="utf-8")
        return path

    def _run(self, schema: Path, target: Path, **overrides):
        fields = {"repo_shape": "monorepo:a", "team_lead": "Ada", **overrides}
        return _run_init_in_process(self.env, self.home, target, schema, **fields)

    def test_a_fixture_key_missing_invalid_or_naming_an_unknown_rule_is_refused_before_any_write(self):
        target = self.root / "missing"
        rc, axi, err = self._run(self._fixture(), target, team_lead=None)
        self.assertEqual(rc, 2, f"stderr={err[-600:]!r}")
        self.assertIs(axi.get("ok"), False)
        warnings = " ".join(axi.get("warnings", []))
        self.assertIn("missing required value(s)", warnings)
        self.assertIn("--team-lead", warnings, "§S2: the required check names the ask flag")
        self.assertFalse(target.exists(), "refused before anything is written")
        # Row (was test_a_fixture_ask_key_is_validated_before_any_write)
        with self.subTest(row='invalid ask value'):
            target = self.root / "invalid"
            rc, axi, err = self._run(self._fixture(), target, team_lead="Ada Lovelace")
            self.assertEqual(rc, 2, f"stderr={err[-600:]!r}")
            self.assertIs(axi.get("ok"), False)
            warnings = " ".join(axi.get("warnings", []))
            self.assertTrue("TEAM_LEAD" in warnings or "--team-lead" in warnings, warnings)
            self.assertFalse(target.exists(), "refused before anything is written")
        # Row (was test_an_unknown_rule_name_is_a_load_time_error)
        with self.subTest(row='unknown rule or check'):
            self.assertIsInstance(_scaffold_seam("load_schema")(SCHEMA_PATH), object)
            for kwargs, bad in (({"rule": "no_such_rule_r43"}, "no_such_rule_r43"),
                                ({"validate": "no_such_check_r43"}, "no_such_check_r43")):
                with self.subTest(bad=bad):
                    with self.assertRaises(scaffold.ScaffoldError) as ctx:
                        _scaffold_seam("load_schema")(self._fixture(**kwargs))
                    self.assertIn(bad, str(ctx.exception))
                    target = self.root / f"unknown-{bad}"
                    rc, axi, _err = self._run(self._fixture(**kwargs), target)
                    self.assertEqual((rc, axi.get("ok")), (2, False))
                    self.assertFalse(target.exists(), "refused before anything is written")

    def test_fixture_keys_are_asked_derived_and_rendered_per_scope(self):
        target = self.root / "proj"
        rc, axi, err = self._run(self._fixture(), target)
        self.assertEqual(rc, 0, f"stderr={err[-800:]!r}")
        root_env = parse_env_file(target / ".env")
        self.assertEqual((root_env.get("TEAM_LEAD"), root_env.get("TEAM_CHANNEL")),
                         ("Ada", DERIVED_SANDESH), f"root .env={root_env!r}")
        sub_env = parse_env_file(target / "a" / ".env")
        self.assertEqual(sub_env.get("TEAM_CHANNEL"), DERIVED_SANDESH, f"a/.env={sub_env!r}")
        self.assertNotIn("TEAM_LEAD", sub_env, "a root-scoped key stays out of a sub-project")
        # Row (was test_without_the_fixture_entries_nothing_extra_is_rendered): Control: the same
        # args against the real schema render no fixture key.
        with self.subTest(row='control: no fixture entries'):
            target = self.root / "control"
            rc, _axi, err = self._run(SCHEMA_PATH, target)
            self.assertEqual(rc, 0, f"stderr={err[-800:]!r}")
            text = (target / ".env").read_text(encoding="utf-8")
            self.assertEqual((_key_lines(text, "TEAM_LEAD"), _key_lines(text, "TEAM_CHANNEL")),
                             ([], []))
            self.assertEqual(_key_lines(text, "SANDESH_PROJECT"), [f"SANDESH_PROJECT={DERIVED_SANDESH}\n"])


# ------------------------------------------------------------------ strict schema load ----

#: A well-formed fixture ask entry; each malformed case below edits one field.
_GOOD_ASK = {
    "name": '"TEAM_LEAD"', "description": '"fixture: an asked key"', "required": "true",
    "file": '".env"', "scope": '"root"', "source": '"ask"', "flag": '"--team-lead"',
    "validate": '"non_empty"', "readers": '["fixture"]',
}


def _table(table: str, fields: dict) -> str:
    return f"\n[[{table}]]\n" + "".join(f"{k} = {v}\n" for k, v in fields.items())


class StrictSchemaLoadTest(unittest.TestCase):
    """§S2 "Loading and validating the schema" (C4 FIX F5/F6) —
    ``load_schema`` itself refuses each malformed entry, naming the key and
    the field, before ``init`` does anything."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="r43-strict-"))
        self.table, _ = _schema_table()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _refused(self, fields: dict, key: str, *words: str) -> None:
        path = _schema_with(self.root, _table(self.table, fields))
        with self.assertRaises(scaffold.ScaffoldError) as ctx:
            scaffold.load_schema(path)
        message = str(ctx.exception)
        for word in (key, *words):
            self.assertIn(word, message, f"the refusal names {word!r}; got {message!r}")

    def test_the_packaged_schema_loads(self):
        # MIGRATED at CR-MDB-118 (VERIFY F2, PRD D6 2026-12-06): presence and absence, never
        # the exact key set.
        names = {e["name"] for e in scaffold.load_schema(SCHEMA_PATH)}
        self.assertEqual(sorted(SCHEMA_KEYS - names), [])
        self.assertNotIn(RETIRED_ORCHESTRATOR_KEY, names)

    def test_each_malformed_entry_is_refused_naming_the_key_and_the_field(self):
        fields = dict(_GOOD_ASK)
        del fields["description"]
        self._refused(fields, "TEAM_LEAD", "description")
        # Row (was test_an_entry_without_readers_is_refused)
        with self.subTest(row='no readers'):
            fields = dict(_GOOD_ASK)
            del fields["readers"]
            self._refused(fields, "TEAM_LEAD", "readers")
        # Row (was test_readers_that_are_not_a_list_of_strings_are_refused)
        with self.subTest(row='readers not a list of strings'):
            self._refused({**_GOOD_ASK, "readers": '"fixture"'}, "TEAM_LEAD", "readers")
        # Row (was test_a_capture_entry_without_a_step_is_refused)
        with self.subTest(row='capture without a step'):
            fields = {k: v for k, v in _GOOD_ASK.items() if k != "flag"}
            self._refused({**fields, "source": '"capture"'}, "TEAM_LEAD", "step")
        # Row (was test_an_override_not_starting_with_dashes_is_refused)
        with self.subTest(row='override without dashes'):
            fields = {k: v for k, v in _GOOD_ASK.items() if k != "flag"}
            fields.update(source='"derive"', rule='"remove_whitespace"',
                          inputs='["PROJECT_NAME"]', override='"team-lead"')
            self._refused(fields, "TEAM_LEAD", "override")
        # Row (was test_a_non_boolean_required_is_refused)
        with self.subTest(row='non-boolean required'):
            self._refused({**_GOOD_ASK, "required": '"yes"'}, "TEAM_LEAD", "required")
        # Row (was test_a_derive_input_neither_a_key_nor_an_init_input_is_refused_at_load_time)
        with self.subTest(row='unknown derive input'):
            fields = {k: v for k, v in _GOOD_ASK.items() if k != "flag"}
            fields.update(source='"derive"', rule='"remove_whitespace"',
                          inputs='["no_such_input_r43"]')
            self._refused(fields, "TEAM_LEAD", "inputs", "no_such_input_r43")
        # Row (was test_an_env_local_key_scoped_to_sub_projects_is_refused)
        with self.subTest(row='.env.local scoped to sub-projects'):
            self._refused({**_GOOD_ASK, "file": '".env.local"', "scope": '"root+sub"'},
                          "TEAM_LEAD", ".env.local", "root+sub")
        # Row (was test_mode_is_no_longer_an_init_input_a_derive_rule_may_name): §S4.3: ``mode``
        # leaves ``DERIVE_INIT_INPUTS`` — nothing names it once ``WORKFLOW_ORCHESTRATOR`` reads the
        # key — so a schema deriving from it is refused.
        with self.subTest(row='derive input mode'):
            table, _entries = _schema_table()
            path = _schema_with(self.root, (
                f"\n[[{table}]]\n"
                'name = "MODE_ECHO"\n'
                'description = "fixture: derived from the init input mode"\n'
                "required = false\n"
                'file = ".env"\n'
                'scope = "root"\n'
                'source = "derive"\n'
                'rule = "remove_whitespace"\n'
                'inputs = ["mode"]\n'
                'validate = "non_empty"\n'
                'readers = ["fixture"]\n'))
            with self.assertRaises(scaffold.ScaffoldError) as ctx:
                scaffold.load_schema(path)
            self.assertIn("derive input 'mode'", str(ctx.exception))


class RootEnvLocalKeyTest(unittest.TestCase):
    """§S2 (C4 FIX F6) — a root-scoped `.env.local` key renders into
    `.env.local` (not `.env`) and is read back by ``read_registry_value``."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="r43-local-"))
        self.env = _sandbox_env(self.root)
        self.home = Path(self.env["MODELB_HOME"])
        write_install_toml(str(self.home), harnesses=("pi",))

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_a_root_env_local_key_renders_there_and_reads_back(self):
        table, _ = _schema_table()
        schema = _schema_with(self.root, _table(table, {
            **_GOOD_ASK, "name": '"LOCAL_NOTE"', "flag": '"--local-note"',
            "file": '".env.local"'}))
        target = self.root / "proj"
        rc, _axi, err = _run_init_in_process(self.env, self.home, target, schema,
                                             local_note="hello")
        self.assertEqual(rc, 0, f"stderr={err[-800:]!r}")
        self.assertEqual(parse_env_file(target / ".env.local").get("LOCAL_NOTE"), "hello")
        self.assertNotIn("LOCAL_NOTE", parse_env_file(target / ".env"))
        self.assertEqual(
            scaffold.read_registry_value(target, scaffold.load_schema(schema), "LOCAL_NOTE"),
            "hello")


# ------------------------------------------------------------------ run_agents ----


class AgentsVerbReadsScaffoldedStacksTest(unittest.TestCase):
    """§S2 regression pin — `modelb-axi agents` still reads PROJECT_STACKS from
    a scaffolded `.env` (now carrying the schema's new keys), and `--stacks`
    rewrites that one line only."""

    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp(prefix="r43-agents-"))
        cls.target = cls.root / "proj"
        cls.result = _init(cls.root, cls.target)
        cls.home = cls.root / "mbhome"

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)

    def _agents(self, stacks):
        out, err = io.StringIO(), io.StringIO()
        args = argparse.Namespace(stacks=stacks, force_managed=False)
        # MIGRATED (CR-MDB-095 §S4): `agents` now writes Pi's trust.json, so the run pins
        # PI_CODING_AGENT_DIR to the class sandbox's agent dir (never the real ~/.pi).
        # CR-MDB-099 §S9: and HOME to the class sandbox, which holds no Crucible manifest, so a
        # bun run never reads the installed declaration schema.
        agent_dir = _sandbox_env(self.root)["PI_CODING_AGENT_DIR"]
        with (
            mock.patch.dict(os.environ, {"PI_CODING_AGENT_DIR": agent_dir,
                                         "HOME": str(self.root)}),
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err),
        ):
            rc = scaffold.run_agents(args, self.home, project_root=self.target)
        return rc, decode_axi(out.getvalue()), err.getvalue()

    def test_agents_renders_from_the_recorded_project_stacks_then_rewrites_only_that_line(self):
        self.assertEqual(self.result.returncode, 0, self.result.stderr[-800:])
        rc, axi, err = self._agents(None)
        self.assertEqual((rc, axi.get("stacks")), (0, [STACKS]), f"stderr={err[-600:]!r}")
        before = (self.target / ".env").read_text(encoding="utf-8")
        rc, axi, err = self._agents("bun")
        self.assertEqual((rc, axi.get("stacks")), (0, ["bun"]), f"stderr={err[-600:]!r}")
        after = (self.target / ".env").read_text(encoding="utf-8")
        self.assertEqual(_key_lines(after, "PROJECT_STACKS"), ["PROJECT_STACKS=bun\n"])
        self.assertEqual(_without_keys(after, "PROJECT_STACKS"),
                         _without_keys(before, "PROJECT_STACKS"))


# ------------------------------------------------ §S3 gates: shipped text ----
#
# The gates read the SHIPPED trees only — `skills-src/`, `generator/templates/`,
# `hooks-src/` (and, for the no-project-value gate, the schema itself). The
# records (`docs/`, `archive/`, `audits/`) and tests are not shipped and are out
# of scope. Crucible's imported bundles are exempt from both gates: their keys
# and examples are Crucible's contract (skills-src/CRUCIBLE-HANDOVER.md).


#: A registry key's shape.
_KEY_SHAPE = r"[A-Z][A-Z0-9_]+"
#: (a) ``KEY=`` — never ``KEY==`` (a comparison) and never inside a longer
#: identifier or a ``$KEY`` reference.
_ASSIGNED_NAME_RE = re.compile(r"(?<![A-Za-z0-9_$])(" + _KEY_SHAPE + r")=(?!=)")
#: (b) an env-style name (it carries an underscore) on a line that also
#: mentions a ``.env`` file or "registry". The underscore keeps ordinary
#: upper-case prose words (NEVER, ONCE, CR, NNN) out.
_ENV_STYLE_NAME_RE = re.compile(
    r"(?<![A-Za-z0-9_])([A-Z][A-Z0-9]*_[A-Z0-9_]*[A-Z0-9])(?![A-Za-z0-9_])")
#: A line about project settings: a ``.env`` / ``.env.local`` file (never
#: ``os.environ``), the registry, or "project settings" (C4 FIX F3).
_REGISTRY_LINE_RE = re.compile(r"\.env\b|registry|project settings", re.IGNORECASE)
#: (c) a ``$KEY`` / ``${KEY}`` reference — anywhere (C4 FIX F3).
_DOLLAR_NAME_RE = re.compile(r"\$\{?(" + _KEY_SHAPE + r")(?![A-Za-z0-9_])")
#: (d) a read through ``environ[...]`` / ``environ.get(...)`` / ``getenv(...)``.
_ENVIRON_NAME_RE = re.compile(
    r"(?:\benviron\s*\[|\benviron\.get\(|\bgetenv\()\s*[\"'](" + _KEY_SHAPE + r")[\"']")
#: (e) an inline-code span that IS a key-shaped name (``OWNER`` included, no
#: underscore needed), on a line about project settings.
_CODE_NAME_RE = re.compile(r"^(" + _KEY_SHAPE + r")$")
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")
#: Files whose prose is Markdown: only their fenced blocks and inline code
#: spans are "code". Any other file (the extension-less hook scripts) is code.
_MARKDOWN_SUFFIXES = (".md", ".tmpl")


def _registry_names_named(path: str, text: str) -> list[tuple[int, str]]:
    """``(line, name)`` for every registry key ``text`` NAMES: a name of the
    key shape that appears (a) as ``KEY=`` in code — a fenced block or inline
    code span in Markdown, anywhere in any other file; (b) env-style on a
    line about project settings; (c) as ``$KEY`` / ``${KEY}``; (d) read
    through ``environ[...]`` / ``environ.get(...)`` / ``getenv(...)``; or (e)
    as a whole inline-code span on a line about project settings (§S3,
    C4 FIX F3)."""
    markdown = path.endswith(_MARKDOWN_SUFFIXES)
    found, in_fence = [], False
    for number, line in enumerate(text.splitlines(), 1):
        if markdown and _FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        spans = _INLINE_CODE_RE.findall(line)
        codes = [line] if (in_fence or not markdown) else spans
        names = {m.group(1) for code in codes for m in _ASSIGNED_NAME_RE.finditer(code)}
        names |= {m.group(1) for m in _DOLLAR_NAME_RE.finditer(line)}
        names |= {m.group(1) for m in _ENVIRON_NAME_RE.finditer(line)}
        if _REGISTRY_LINE_RE.search(line):
            names |= {m.group(1) for m in _ENV_STYLE_NAME_RE.finditer(line)}
            names |= {s.strip() for s in spans if _CODE_NAME_RE.match(s.strip())}
        found.extend((number, name) for name in sorted(names))
    return found


if __name__ == "__main__":
    unittest.main()
