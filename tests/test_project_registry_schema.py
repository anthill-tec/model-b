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
import inspect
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
    CONFORMING_SAMPLE,
    GIT_ISOLATION_ENV,
    PRODUCTION_BRANCH_KEY,
    SCOPE_PROBING_SKILL_REL,
    at_line,
    decode_axi,
    gh_sandbox_bin,
    gitignore_block,
    installed_crucible_file,
    md_section,
    parse_env_file,
    registration_route_findings,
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

#: Every §S1 field; nothing else may appear in an entry (no value, no default:
#: "it carries rules only, never a project's value"). ``when`` is CR-MDB-045
#: §S3's field: the requirement id a key's rendering is conditional on
#: (MIGRATED at CR-MDB-045 C1 RED).
S1_FIELDS = frozenset({
    "name", "description", "required", "file", "scope", "source",
    "flag", "rule", "inputs", "step", "override", "validate", "readers", "when",
})
LEGAL_FILES = frozenset({".env", ".env.local"})
LEGAL_SCOPES = frozenset({"root", "root+sub"})
LEGAL_SOURCES = frozenset({"ask", "derive", "capture"})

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


def _outside_section(text: str, heading_prefix: str) -> str:
    """``text`` without the ``## `` section whose heading starts with
    ``heading_prefix`` (the heading line and its body, up to the next ``## ``)."""
    out: list[str] = []
    inside = False
    for line in text.splitlines(keepends=True):
        if line.startswith(heading_prefix):
            inside = True
            continue
        if inside and line.startswith("## "):
            inside = False
        if not inside:
            out.append(line)
    return "".join(out)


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

def _golden_setup_tasks(today: str) -> list[str]:
    """The setup tasks the queue README carried as they stood at CR-MDB-048 (the key in ``.env``,
    CR-MDB-043 §S2), less the multi-mode Sandesh task, whose CR-MDB-047 form is pinned by
    ``tests.test_init_sandesh_address_and_envrc``.

    MIGRATED PIN (CR-MDB-048 C2 RED, §S2; was ``_golden_readme``): ``init`` writes no queue
    README; its setup tasks — the dated scaffold line among them, so the scaffold date moves into
    ``AGENTS.md`` — are carried, as they stand, by the root ``AGENTS.md``'s ``## Setup``
    section. The README's title, header slots, table and Notes log are not scaffolded (the
    header slots are pinned by ``tests.test_project_setup_section``).

    MIGRATED PIN (CR-MDB-106 §S3.1, AC6; was ``GOLDEN_KEY_TASK``, the README's "paste the key …
    manual step (registrations are manual in scaffold v1)" task): the key task's words change, so
    it leaves the golden; the test asserts the routes it names instead."""
    return [
        f"- [x] Scaffold via `modelb-axi init` — {today}",
        "- [ ] Confirm the remote owner matches `REPO_OWNER` in `.env` before "
        "the first wave-boundary gate",
    ]


#: A line carrying one of the README's header slots (CR-MDB-048 §S2), wherever ``AGENTS.md`` puts it.
HEADER_SLOT_LINE_RE = re.compile(r"Design contract|Evidence base|Ontology")
#: The two Workflow-rules bullets CR-MDB-048 §S2 rewrites (they named the queue README).
#: MIGRATED at CR-MDB-106 (§S3.5, AC6): no rendered Workflow rule opens with either, so the
#: registration rule no longer says registrations are manual.
RETIRED_RULE_PREFIXES = ("- Queue (`docs/changes/README.md`)", "- Registrations are manual")
#: MIGRATED at CR-MDB-125 (§S1): the Run context bullet joins the board bullet before it, so no
#: rendered Workflow rule opens with it; its facts are pinned in that bullet by
#: tests.test_scaffold's ScaffoldedAgentsMdMergedBulletsTest.
MERGED_RULE_PREFIX = "- Run context"


#: The scaffolded agent-naming line's opening, as ``_render_agents_md`` renders it today.
GOLDEN_NAMING_LINE_PREFIX = f"- CR ids: `CR-{ACRONYM}-NNN`."
#: CR-MDB-118 §S1.2: the golden's orchestrator identity line.
#: MIGRATED at CR-MDB-100 (§S4.4): the line is now exactly the spec's text
#: (:func:`_golden_orchestrator_line`), compared in place.
GOLDEN_ORCHESTRATOR_LINE_PREFIX = "- Orchestrator:"


def _golden_orchestrator_line(label: str, mode: str) -> str:
    """CR-MDB-100 §S4.4: the scaffolded ``AGENTS.md``'s orchestrator line, exactly."""
    return (
        f"- Orchestrator: `WORKFLOW_ORCHESTRATOR` in `.env` is `{label}`; mode: "
        f"`ORCHESTRATION_MODE` in `.env` is `{mode}` (mode-aware — solo `vidushi-<token>`, "
        "multi `Mainline-<token>`; a Track sets `track<N>-<token>` at launch)."
    )
#: CR-MDB-046 §S2: a pointer to the ``crucible`` skill's Identity section, in either order.
CRUCIBLE_IDENTITY_POINTER_RE = re.compile(
    r"`crucible` skill\b.{0,40}\bIdentity\b|\bIdentity\b.{0,40}`crucible` skill\b")
#: CR-MDB-046 §S4: the Skill-freeze stack line's kept prefix; the rest of the line is pinned
#: phrase-level by :func:`stack_line_findings`.
#:
#: MIGRATED PIN (CR-MDB-085 cycle 277 RED, §S1.5/AC3; was "- python: use the `python` stack
#: skills and generated RED/GREEN/VERIFY/FIX agents"): the line names a stack's skill only where
#: one is declared, and the fixture's ``python`` declares none, so the kept prefix is the stack's
#: own bullet; the generated agents it named stay pinned, with the absent stack skill, by
#: :func:`stack_line_findings`.
GOLDEN_STACK_LINE_PREFIX = f"- {STACKS}:"
#: CR-MDB-085 §S1.5: a stack line naming a stack skill — the same pattern
#: ``tests.test_stack_skills.AgentsMdStackLineTest`` holds a skill-less stack's line to.
STACK_SKILL_MENTION_RE = re.compile(r"(?i)stack skill")
#: CR-MDB-085 §S1.5: a stack line's stack-skill clause — its backticked names before "stack
#: skill(s)", as ``scaffold._stack_skill_clause`` writes it.
STACK_SKILL_CLAUSE_RE = re.compile(r"((?:`[^`]+`(?:, )?)+) stack skills?\b", re.IGNORECASE)
#: MIGRATED at CR-MDB-119 (§S2/AC6): the fixture's ``python`` declares one stack skill,
#: ``scope-probing`` (was none), so its stack line names exactly that one.
PYTHON_STACK_SKILLS = ["scope-probing"]
STACK_SKILL_FINDING = "does not name exactly python's declared stack skill, `scope-probing`"


def _stack_skill_names(line: str) -> list[str] | None:
    """The stack skills a stack line names, in order; ``None`` when it mentions a stack skill
    outside a clause of backticked names (so names none it can be held to)."""
    clauses = STACK_SKILL_CLAUSE_RE.findall(line)
    if len(STACK_SKILL_MENTION_RE.findall(line)) != len(clauses):
        return None
    return [name for clause in clauses for name in re.findall(r"`([^`]+)`", clause)]


def stack_line_findings(line: str) -> list[str]:
    """CR-MDB-046 §S4: a scaffolded Skill-freeze stack line says its agents are rendered at
    scaffold time and re-rendered with ``modelb-axi agents``, and no longer calls them frozen.

    CR-MDB-085 §S1.5/AC3: the line names exactly the stack skills its stack declares, and still
    names the generated RED/GREEN/VERIFY/FIX agents its old kept prefix carried. MIGRATED at
    CR-MDB-119 (§S2/AC6): this module's ``python`` declares ``scope-probing``
    (:data:`PYTHON_STACK_SKILLS`); before, it declared none and the line named no stack skill."""
    problems = []
    if _stack_skill_names(line) != PYTHON_STACK_SKILLS:
        problems.append(STACK_SKILL_FINDING)
    if "generated RED/GREEN/VERIFY/FIX agents" not in line:
        problems.append("does not name the generated RED/GREEN/VERIFY/FIX agents")
    if re.search(r"\bfrozen\b", line, re.IGNORECASE):
        problems.append("still calls the agents frozen")
    if not re.search(r"\brendered at scaffold time\b", line):
        problems.append("does not say the agents are rendered at scaffold time")
    if not re.search(r"\bre-render\w*\b.{0,40}`modelb-axi agents`", line):
        problems.append("does not name re-rendering with `modelb-axi agents`")
    return problems


def _without_stack_lines(text: str) -> str:
    return "\n".join(ln for ln in text.splitlines()
                     if not ln.startswith(GOLDEN_STACK_LINE_PREFIX))


def _golden_agents_md(label: str, mode: str) -> str:
    """Today's project AGENTS.md WITHOUT its capability-contract section.

    MIGRATED PIN (CR-MDB-045 C2 RED): the contract section is now rendered
    from the installation's recorded verdicts (CR-MDB-045 §S5), pinned by
    tests.test_project_tools_setup; the comparison below strips it from the
    emitted file (:func:`_without_capability_contract`).

    MIGRATED PIN (CR-MDB-048 C2 RED, §S2): the two Workflow-rules bullets that
    named the queue README (``RETIRED_RULE_PREFIXES``) are rewritten in a form
    the spec leaves open (pinned by ``tests.test_project_setup_section``); the
    ``## Setup`` section and the header-slot lines are new. The comparison below
    leaves those out (:func:`_agents_md_without_cr048_additions`)."""
    return (
        f"# {NAME} — project AGENTS.md\n"
        "\n"
        "Project-level conventions for every session/agent working this repo. "
        "Scaffolded by `modelb-axi init`.\n"
        "\n"
        "## Identity & naming (registry: `.env` at the project root)\n"
        f"- Project **{NAME}** · token `{TOKEN}` · acronym `{ACRONYM}` · owner `{OWNER}`.\n"
        # MIGRATED at CR-MDB-100 (§S4.4): the orchestrator line is the spec's text.
        f"{_golden_orchestrator_line(label, mode)}\n"
        f"- CR ids: `CR-{ACRONYM}-NNN`. Crucible agentIds follow the stack "
        "client's agent-naming header — never improvised.\n"
        "\n"
        "## Workflow rules\n"
        "- A **wave** is a grouping of CRs marking an execution boundary; setup "
        "tasks and releases are NOT waves.\n"
        "- Queue (`docs/changes/README.md`) holds STRUCTURE only; live status is "
        "DERIVED on the Crucible board.\n"
        "- Run context (post-036): workflow cycle context is attached by the "
        "tooling at ingest time — never hand-export cycle identifiers into the "
        "environment or into this file.\n"
        "- Registrations are manual in scaffold v1 — complete the manual setup "
        "tasks in the queue README.\n"
        "\n"
        f"## Skill freeze (derived from --stacks: {STACKS})\n"
        f"- {STACKS}: use the `{STACKS}` stack skills and generated "
        "RED/GREEN/VERIFY/FIX agents as frozen at scaffold time.\n"
        "\n"
        "## Harness anchors (installed set: pi)\n"
        "- pi (pi.dev): reads `AGENTS.md` natively — no separate anchor file emitted.\n"
        "\n"
        "## Generator note\n"
        "- Agents regenerate from the INSTALLATION's generator assets — never "
        "from a per-project copy.\n"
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


def _without_capability_contract(text: str) -> str:
    """``text`` with its ``## Harness capability contract`` section (heading
    to the next ``## `` heading) removed."""
    start = text.find("## Harness capability contract")
    if start == -1:
        return text
    end = text.find("\n## ", start)
    return text[:start] + (text[end + 1:] if end != -1 else "")


def _agents_md_without_cr048_additions(text: str) -> str:
    """``text`` without what CR-MDB-048 §S2 adds to the root ``AGENTS.md``: its ``## Setup``
    section, every header-slot line, and a ``## `` heading left with an empty body by their
    removal."""
    lines = [ln for ln in _outside_section(text, "## Setup").splitlines()
             if not HEADER_SLOT_LINE_RE.search(ln)]
    kept: list[str] = []
    for i, line in enumerate(lines):
        if line.startswith("## "):
            body = []
            for nxt in lines[i + 1:]:
                if nxt.startswith("## "):
                    break
                body.append(nxt)
            if not any(b.strip() for b in body):
                continue
        kept.append(line)
    return "\n".join(kept) + "\n"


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

    def _entries(self) -> list[dict]:
        self.assertTrue(
            SCHEMA_PATH.is_file(),
            f"§S1: the project-settings schema must exist at {SCHEMA_PATH}",
        )
        return _schema_table()[1]

    def test_schema_declares_every_registry_key(self):
        # MIGRATED PIN (CR-MDB-045 C2 RED): was ..._exactly_the_eight_registry_keys.
        # MIGRATED at CR-MDB-118 (VERIFY F2, PRD D6 2026-12-06; was
        # test_schema_declares_exactly_the_registry_keys): presence and absence, never the
        # exact key set.
        names = [str(e.get("name")) for e in self._entries()]
        self.assertEqual(
            len(names), len(set(names)), f"§S1: a key is declared twice: {names}")
        self.assertEqual(
            sorted(SCHEMA_KEYS - set(names)), [],
            "§S1/AC + CR-MDB-045 §S4: every registry key is declared",
        )
        self.assertNotIn(RETIRED_ORCHESTRATOR_KEY, names,
                         "CR-MDB-118 §S1.1: WORKFLOW_ORCHESTRATOR replaces ORCHESTRATOR_LABEL")

    def test_every_entry_carries_every_s1_field_with_a_legal_value(self):
        for entry in self._entries():
            name = str(entry.get("name"))
            with self.subTest(key=name):
                stray = sorted(set(entry) - S1_FIELDS)
                self.assertEqual(
                    stray, [],
                    f"§S1: {name} carries fields outside §S1 (a schema holds rules, "
                    f"never a value): {stray}",
                )
                for field in ("name", "description", "required", "file", "scope",
                              "source", "validate", "readers"):
                    self.assertIn(field, entry, f"§S1: {name} lacks `{field}`")
                self.assertRegex(name, r"^[A-Z][A-Z0-9_]*$")
                self.assertIsInstance(entry["description"], str)
                self.assertTrue(entry["description"].strip(), f"§S1: {name} description empty")
                self.assertIsInstance(entry["required"], bool, f"§S1: {name}.required")
                self.assertIn(entry["file"], LEGAL_FILES, f"§S1: {name}.file")
                self.assertIn(entry["scope"], LEGAL_SCOPES, f"§S1: {name}.scope")
                self.assertIn(entry["source"], LEGAL_SOURCES, f"§S1: {name}.source")
                self.assertIsInstance(entry["validate"], str)
                self.assertTrue(entry["validate"].strip(), f"§S1: {name}.validate empty")
                readers = entry["readers"]
                self.assertIsInstance(readers, list, f"§S1: {name}.readers")
                self.assertTrue(readers, f"§S1: {name}.readers names no reader")
                self.assertTrue(
                    all(isinstance(r, str) and r.strip() for r in readers),
                    f"§S1: {name}.readers must be non-empty strings; got {readers!r}",
                )

    def test_each_source_carries_its_own_fields_and_no_other(self):
        keys = {e.get("name") for e in self._entries()}
        for entry in self._entries():
            name, source = entry.get("name"), entry.get("source")
            with self.subTest(key=name, source=source):
                if source == "ask":
                    self.assertRegex(entry.get("flag", ""), r"^--[a-z][a-z0-9-]*$")
                    for absent in ("rule", "inputs", "step", "override"):
                        self.assertNotIn(absent, entry, f"§S1: ask key {name} has `{absent}`")
                elif source == "derive":
                    self.assertIsInstance(entry.get("rule"), str, f"§S1: {name}.rule")
                    self.assertTrue(entry["rule"].strip())
                    inputs = entry.get("inputs") or []
                    self.assertIsInstance(inputs, list, f"§S1: {name}.inputs")
                    self.assertTrue(inputs, f"§S1: derive key {name} names no input")
                    for item in inputs:
                        self.assertTrue(
                            item in keys or (isinstance(item, str) and item.isidentifier()
                                             and item.islower()),
                            f"§S1: {name} input {item!r} is neither a schema key nor "
                            "an init input",
                        )
                    self.assertNotIn("flag", entry)
                    self.assertNotIn("step", entry)
                    if "override" in entry:
                        self.assertRegex(entry["override"], r"^--[a-z][a-z0-9-]*$")
                else:
                    self.assertIsInstance(entry.get("step"), str, f"§S1: {name}.step")
                    self.assertTrue(entry["step"].strip())
                    for absent in ("flag", "rule", "inputs", "override"):
                        self.assertNotIn(absent, entry, f"§S1: capture key {name} has `{absent}`")

    def test_todays_asked_keys_keep_their_init_flags(self):
        by_name = _entries_by_name() if SCHEMA_PATH.is_file() else {}
        for key, flag in ASK_FLAGS.items():
            with self.subTest(key=key):
                entry = by_name.get(key, {})
                self.assertEqual(
                    (entry.get("source"), entry.get("flag")), ("ask", flag),
                    f"§S1: {key} is asked by `init {flag}`; got {entry!r}",
                )

    def test_crucible_project_key_is_captured_into_the_root_env(self):
        entry = _entries_by_name().get("CRUCIBLE_PROJECT_KEY", {}) if SCHEMA_PATH.is_file() else {}
        self.assertEqual(
            (entry.get("file"), entry.get("source"), entry.get("scope")),
            (".env", "capture", "root"),
            "§S1: CRUCIBLE_PROJECT_KEY moves to the committed root `.env` and is "
            f"captured at Crucible registration; got {entry!r}",
        )

    def test_sandesh_project_derives_from_project_name_with_an_override_flag(self):
        entry = _entries_by_name().get("SANDESH_PROJECT", {}) if SCHEMA_PATH.is_file() else {}
        self.assertEqual(
            (entry.get("source"), entry.get("inputs"), entry.get("override"),
             entry.get("file")),
            ("derive", ["PROJECT_NAME"], "--sandesh-project", ".env"),
            f"§S1: SANDESH_PROJECT derives from PROJECT_NAME, overridable by "
            f"--sandesh-project, in `.env`; got {entry!r}",
        )

    def test_workflow_orchestrator_derives_from_the_init_mode_and_the_token(self):
        # MIGRATED at CR-MDB-118 (§S1.1; was
        # test_orchestrator_label_derives_from_the_init_mode_and_the_token): the same
        # derivation, inputs and scope, under WORKFLOW_ORCHESTRATOR.
        entry = _entries_by_name().get(ORCHESTRATOR_KEY, {}) if SCHEMA_PATH.is_file() else {}
        # MIGRATED at CR-MDB-100 (§S4.3): its inputs are the key ORCHESTRATION_MODE and
        # PROJECT_TOKEN (was the init input `mode`).
        self.assertEqual(entry.get("source"), "derive", f"§S1: got {entry!r}")
        self.assertEqual(entry.get("inputs"), ["ORCHESTRATION_MODE", "PROJECT_TOKEN"],
                         f"CR-MDB-100 §S4.3: got {entry!r}")
        self.assertNotIn("override", entry, "the orchestrator key has no override flag")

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

    def test_the_schema_declares_no_orchestrator_label(self):
        """CR-MDB-118 §S1.1: the old key is gone from the schema the loader reads."""
        names = {e["name"] for e in scaffold.load_schema(SCHEMA_PATH)}
        self.assertNotIn(RETIRED_ORCHESTRATOR_KEY, names,
                         "§S1.1: WORKFLOW_ORCHESTRATOR replaces ORCHESTRATOR_LABEL")

    def test_workflow_orchestrator_readers_are_the_skills_and_the_setup_task_not_the_clients(self):
        """CR-MDB-118 §S1.1: its readers list the skills and init's Setup task, not the Crucible
        clients."""
        by_name = {e["name"]: e for e in scaffold.load_schema(SCHEMA_PATH)}
        readers = list(by_name.get(ORCHESTRATOR_KEY, {}).get("readers", []))
        self.assertTrue(any("bootstrap" in r and "shutdown" in r for r in readers), readers)
        self.assertTrue(any("init" in r and re.search(r"(?i)\bsetup\b", r) for r in readers),
                        f"§S1.1: init's Setup task reads the key; readers={readers!r}")
        self.assertEqual([r for r in readers if re.search(r"(?i)crucible\b.{0,20}\bclient", r)],
                         [], f"§S1.1: no Crucible client reads the key; readers={readers!r}")

    def test_scopes_reproduce_todays_sub_project_registry(self):
        """A monorepo sub-project's `.env` carries today's five keys and never
        PROJECT_STACKS or the project key (§S2 byte-identity)."""
        by_name = _entries_by_name() if SCHEMA_PATH.is_file() else {}
        expected = {
            "PROJECT_NAME": "root+sub", "PROJECT_TOKEN": "root+sub",
            # MIGRATED at CR-MDB-118 (§S1.1): WORKFLOW_ORCHESTRATOR keeps the old key's scope.
            "PROJECT_ACRONYM": "root+sub", ORCHESTRATOR_KEY: "root+sub",
            "REPO_OWNER": "root+sub", "PROJECT_STACKS": "root",
            "CRUCIBLE_PROJECT_KEY": "root",
            # MIGRATED at CR-MDB-100 (§S4.1): ORCHESTRATION_MODE is root+sub.
            "ORCHESTRATION_MODE": "root+sub",
        }
        actual = {k: by_name.get(k, {}).get("scope") for k in expected}
        self.assertEqual(actual, expected)

    def test_every_key_lives_in_the_committed_env(self):
        """`.env.local` stays the gitignored overlay with no schema key today."""
        by_name = _entries_by_name() if SCHEMA_PATH.is_file() else {}
        self.assertEqual(
            {k: e.get("file") for k, e in by_name.items()},
            dict.fromkeys(SCHEMA_KEYS, ".env"),
        )

    def test_scaffold_reads_the_packaged_schema_by_default(self):
        self.assertTrue(
            hasattr(scaffold, "PROJECT_SCHEMA_PATH"),
            "§S2 seam: scaffold.PROJECT_SCHEMA_PATH names the default schema",
        )
        self.assertEqual(Path(_scaffold_seam("PROJECT_SCHEMA_PATH")).resolve(),
                         SCHEMA_PATH.resolve())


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

    def test_every_registry_setting_init_flag_is_declared_in_the_schema(self):
        registry_flags = self.flags - NON_REGISTRY_INIT_FLAGS
        self.assertIn("--sandesh-project", registry_flags)
        self.assertEqual(
            sorted(registry_flags - self._declared_flags()), [],
            "§S2: an `init` flag that sets a registry key must be declared in the schema",
        )

    def test_every_init_input_a_derive_rule_names_is_an_init_parser_dest(self):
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

    def test_the_schema_asks_the_key_by_mode_in_the_env_at_root_and_sub_scope(self):
        by_name = {e["name"]: e for e in scaffold.load_schema(SCHEMA_PATH)}
        entry = by_name.get("ORCHESTRATION_MODE", {})
        self.assertEqual(
            {k: entry.get(k) for k in ("required", "file", "scope", "source", "flag",
                                       "validate")},
            {"required": True, "file": ".env", "scope": "root+sub", "source": "ask",
             "flag": "--mode", "validate": "orchestration_mode"},
            f"CR-MDB-100 §S4.1; got {entry!r}")
        names = [e["name"] for e in scaffold.load_schema(SCHEMA_PATH)]
        self.assertEqual(names.index("ORCHESTRATION_MODE") + 1, names.index(ORCHESTRATOR_KEY),
                         f"§S4.1: placed before {ORCHESTRATOR_KEY}; order={names!r}")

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

    def test_the_rule_refuses_a_track_count_below_one_or_not_in_ascii_digits(self):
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

    def test_mode_is_no_longer_an_init_input_a_derive_rule_may_name(self):
        """§S4.3: ``mode`` leaves ``DERIVE_INIT_INPUTS`` — nothing names it once
        ``WORKFLOW_ORCHESTRATOR`` reads the key — so a schema deriving from it is refused."""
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

    def test_the_schema_asks_the_key_by_visibility_in_the_root_env_after_release_targets(self):
        by_name = {e["name"]: e for e in scaffold.load_schema(SCHEMA_PATH)}
        entry = by_name.get(VISIBILITY_KEY, {})
        self.assertEqual(
            {k: entry.get(k) for k in ("required", "file", "scope", "source", "flag",
                                       "validate")},
            {"required": False, "file": ".env", "scope": "root", "source": "ask",
             "flag": "--visibility", "validate": "visibility"},
            f"CR-MDB-115 §S1; got {entry!r}")
        names = [e["name"] for e in scaffold.load_schema(SCHEMA_PATH)]
        self.assertEqual(names.index("RELEASE_TARGETS") + 1, names.index(VISIBILITY_KEY),
                         f"§S1: placed after RELEASE_TARGETS; order={names!r}")

    def test_the_visibility_rule_accepts_public_and_private(self):
        rule = scaffold.VALIDATE_RULES.get("visibility")
        if rule is None:
            self.fail("§S1: VALIDATE_RULES carries `visibility`")
        for good in ("public", "private"):
            with self.subTest(value=good):
                self.assertEqual(rule(good), good)

    def test_the_visibility_rule_refuses_any_other_value(self):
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

    def test_an_empty_flag_fails_through_the_rule_and_is_not_taken_as_absent(self):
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

    def test_the_schema_derives_the_key_in_the_root_env(self):
        by_name = {e["name"]: e for e in scaffold.load_schema(SCHEMA_PATH)}
        entry = by_name.get(PRODUCTION_BRANCH_KEY, {})
        self.assertEqual({k: entry.get(k) for k in ("file", "scope", "source")},
                         {"file": ".env", "scope": "root", "source": "derive"},
                         f"CR-MDB-123 §S3.1: the root .env, derived; got {entry!r}")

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

    def test_the_schema_derives_the_key_last_at_root_scope_from_the_init_input(self):
        entries = scaffold.load_schema(SCHEMA_PATH)
        self.assertEqual(entries[-1].get("name"), "MODELB_VERSION", "§S5.1: the last row")
        entry = entries[-1]
        self.assertEqual(
            {k: entry.get(k) for k in ("required", "file", "scope", "source", "inputs",
                                       "validate", "flag", "override")},
            {"required": True, "file": ".env", "scope": "root", "source": "derive",
             "inputs": ["modelb_version"], "validate": "non_empty", "flag": None,
             "override": None},
            f"§S5.1: never supplied by a flag; got {entry!r}")
        self.assertIn("modelb_version", scaffold.DERIVE_INIT_INPUTS)
        rule = scaffold.DERIVE_RULES.get(entry.get("rule"))
        if rule is None:
            self.fail(f"§S5.1: a named derive rule; got {entry.get('rule')!r}")
        self.assertEqual(rule(modelb_axi.__version__), modelb_axi.__version__)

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

        def test_env_local_does_not_send_the_crucible_key_there(self):
            """§S2 defect: the key lives in `.env`; the overlay's comment must
            not tell the user to fill a Crucible project key into `.env.local`."""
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

        def test_agents_md_setup_section_carries_the_readme_setup_tasks_as_they_stand(self):
            # MIGRATED at CR-MDB-048 C2 RED (§S2; was
            # test_queue_readme_differs_only_in_the_project_key_setup_task): init writes no
            # queue README; the root AGENTS.md's ## Setup section carries its setup tasks as
            # they stand, the dated scaffold line among them, in order; the key task names
            # `.env`, never `.env.local`.
            self.assertFalse((self._target / "docs" / "changes" / "README.md").exists(),
                             "CR-MDB-048 §S2: init writes no queue README")
            agents_md = self._read("AGENTS.md")
            setup = md_section(agents_md, "## Setup")
            self.assertTrue(setup, f"CR-MDB-048 §S2: a ## Setup section; AGENTS.md={agents_md!r}")
            actual = setup.splitlines()
            missing_by_day = []
            for day in self._init_days:
                remaining = iter(actual)
                missing_by_day.append([ln for ln in _golden_setup_tasks(day)
                                       if not any(ln == seen for seen in remaining)])
            self.assertIn([], missing_by_day,
                          f"the README's setup tasks are kept, as they stand, in order; "
                          f"missing={missing_by_day!r} Setup={setup!r}")
            tasks = [ln for ln in actual if "CRUCIBLE_PROJECT_KEY" in ln
                     and "project-meta" not in ln]
            # MIGRATED at CR-MDB-057 C1 RED (§S3): the project-meta task names the key it does
            # not mirror; it is not the key's setup task, so it is left out of this count.
            self.assertEqual(len(tasks), 1, setup)
            self.assertIn("`.env`", tasks[0], "§S2: the setup task names `.env` for the key")
            self.assertNotIn(".env.local", tasks[0], "§S2: the key no longer goes to .env.local")
            # MIGRATED at CR-MDB-106 (§S3.1, AC6; was the golden's "paste the key … manual step
            # (registrations are manual in scaffold v1)" task): the key task names its routes.
            self.assertEqual(registration_route_findings(tasks[0]), [], tasks[0])
            sandesh = [ln for ln in actual if f"Mainline - {DERIVED_SANDESH}" in ln]
            self.assertEqual(len(sandesh), 0 if self.MODE == "solo" else 1,
                             f"the Sandesh task in multi mode only; Setup={setup!r}")

        def test_agents_md_differs_only_in_identity_setup_header_lines_and_workflow_rules(self):
            # MIGRATED at CR-MDB-048 C2 RED (§S2; was
            # test_agents_md_differs_only_in_its_identity_section_naming_sandesh_project): the
            # ## Setup section and the header-slot lines are left out of the comparison
            # (pinned by tests.test_project_setup_section); the Workflow rules keep today's
            # bullets, in order, except the two that named the queue README.
            # MIGRATED at CR-MDB-088 (§S2): the `## lean-ctx` section, written on every verdict
            # and pinned by tests.test_project_tools_setup, is left out of the comparison.
            actual = _agents_md_without_cr048_additions(_outside_section(
                _without_capability_contract(self._read("AGENTS.md")), "## lean-ctx"))
            golden = _golden_agents_md(self.LABEL, self.MODE)
            head, rules = "## Identity & naming", "## Workflow rules"
            a_pre, a_rest = actual.split(head, 1)
            g_pre, g_rest = golden.split(head, 1)
            a_identity, a_post = a_rest.split(rules, 1)
            g_identity, g_post = g_rest.split(rules, 1)
            a_rules, a_post = a_post.split("\n## ", 1)
            g_rules, g_post = g_post.split("\n## ", 1)

            def lines(text: str) -> list[str]:
                return [ln for ln in _without_stack_lines(text).splitlines() if ln.strip()]

            self.assertEqual((lines(a_pre), lines(a_post)), (lines(g_pre), lines(g_post)),
                             "§S2/AC: AGENTS.md outside the identity section, the Setup section, "
                             "the header-slot lines and the Workflow rules is today's")
            remaining_rules = iter(a_rules.splitlines())
            # MIGRATED at CR-MDB-125 (§S1): the Run context bullet is merged into the board
            # bullet, so it is left out of the in-order comparison, and its content is checked
            # below: in one rendered rule, never a bullet of its own.
            kept_rules = [ln for ln in g_rules.splitlines()
                          if ln.strip() and not ln.startswith(RETIRED_RULE_PREFIXES)
                          and not ln.startswith(MERGED_RULE_PREFIX)]
            self.assertEqual(
                [ln for ln in kept_rules if not any(ln == seen for seen in remaining_rules)], [],
                f"CR-MDB-048 §S2: today's other Workflow rules are kept, in order; got {a_rules!r}")
            # MIGRATED at CR-MDB-106 (§S3.5, AC6): the retired bullets are gone from the rendered
            # rules, the "Registrations are manual" one included.
            self.assertEqual([ln for ln in a_rules.splitlines() if ln.startswith(RETIRED_RULE_PREFIXES)],
                             [], f"CR-MDB-106 §S3.5: no retired Workflow rule; got {a_rules!r}")
            # MIGRATED at CR-MDB-125 (§S1): the run context is one rendered rule's content, the
            # board bullet's, and no rule opens with the old Run context label.
            carrying = [ln for ln in a_rules.splitlines()
                        if "cycle context" in ln and "ingest time" in ln
                        and "never hand-export cycle identifiers" in ln]
            self.assertEqual(len(carrying), 1, f"CR-MDB-125 §S1: the run context is kept, in one "
                             f"rule; got {a_rules!r}")
            self.assertIn("Crucible board", carrying[0],
                          f"CR-MDB-125 §S1: the run context sits in the board bullet; got {a_rules!r}")
            self.assertEqual([ln for ln in a_rules.splitlines() if ln.startswith(MERGED_RULE_PREFIX)],
                             [], f"CR-MDB-125 §S1: no separate Run context rule; got {a_rules!r}")
            # MIGRATED at CR-MDB-046 C4 FIX (§S4): the Skill-freeze stack line no longer calls
            # the agents frozen; it keeps GOLDEN_STACK_LINE_PREFIX (the stack's own bullet since
            # CR-MDB-085 §S1.5, which drops its stack-skill clause), is pinned phrase-level by
            # test_agents_md_stack_lines_say_rendered_at_scaffold_time_and_re_rendered, and is
            # left out of this comparison on both sides.
            self.assertEqual(
                len([ln for ln in a_post.splitlines() if ln.startswith(GOLDEN_STACK_LINE_PREFIX)]),
                1, "§S4: exactly one Skill-freeze line for the stack, keeping its prefix")
            self.assertIn("SANDESH_PROJECT", a_identity,
                          f"§S2: the Identity & naming section names SANDESH_PROJECT; got {a_identity!r}")
            # MIGRATED at CR-MDB-046 C1 RED (§S2): the agent-naming line also points to the
            # `crucible` skill's Identity section, in a form the spec leaves open; it is pinned
            # by test_agents_md_naming_line_points_to_the_crucible_skill_identity_section, and
            # every other identity line is still today's, in order.
            # MIGRATED at CR-MDB-118 (§S1.2): the orchestrator's identity line names the variable
            # and its value, in a form the spec leaves open; it is left out of the comparison and
            # checked by presence below.
            # MIGRATED at CR-MDB-100 (§S4.4): the orchestrator line is exactly the spec's text,
            # so it is compared in place, and it is the identity section's one orchestrator line.
            remaining = iter(a_identity.splitlines())
            missing = [line for line in g_identity.splitlines()
                       if not line.startswith(GOLDEN_NAMING_LINE_PREFIX)
                       and not any(line == seen for seen in remaining)]
            self.assertEqual(missing, [], "§S2/AC: today's identity lines are all kept, in order")
            self.assertEqual(
                [ln for ln in a_identity.splitlines()
                 if ln.startswith(GOLDEN_ORCHESTRATOR_LINE_PREFIX)],
                [_golden_orchestrator_line(self.LABEL, self.MODE)],
                f"CR-MDB-100 §S4.4: the orchestrator line names both keys and their values; "
                f"got {a_identity!r}")

        def test_agents_md_naming_line_points_to_the_crucible_skill_identity_section(self):
            """CR-MDB-046 §S2: ``_render_agents_md``'s agent-naming line keeps the CR-id form
            and the agent-naming header, and also points to the ``crucible`` skill's Identity
            section."""
            identity = md_section(self._read("AGENTS.md"), "## Identity & naming")
            lines = [ln for ln in identity.splitlines()
                     if ln.startswith(GOLDEN_NAMING_LINE_PREFIX)]
            self.assertEqual(len(lines), 1, f"exactly one naming line; identity={identity!r}")
            line = lines[0]
            self.assertIn("Crucible agentIds follow the stack client's agent-naming header", line)
            self.assertIn("never improvised", line)
            self.assertRegex(
                line, CRUCIBLE_IDENTITY_POINTER_RE,
                f"§S2: the naming line points to the `crucible` skill's Identity section; "
                f"got {line!r}")

        def test_agents_md_stack_lines_say_rendered_at_scaffold_time_and_re_rendered(self):
            """CR-MDB-046 §S4: ``_render_agents_md``'s Skill-freeze stack line says the agents are
            rendered at scaffold time and re-rendered with ``modelb-axi agents``, never
            "frozen".

            MIGRATED (CR-MDB-085 cycle 277 RED, §S1.5/AC3): the fixture's ``python`` declares
            no stack skill, so its line names none, and still names the generated agents."""
            freeze = md_section(self._read("AGENTS.md"), "## Skill freeze")
            lines = [ln for ln in freeze.splitlines() if ln.startswith(GOLDEN_STACK_LINE_PREFIX)]
            self.assertEqual(len(lines), 1, f"one stack line; section={freeze!r}")
            self.assertEqual(stack_line_findings(lines[0]), [], lines[0])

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

    def test_dry_run_reports_the_override(self):
        self.target.mkdir()
        result = _init(self.root, self.target, "--dry-run", "--sandesh-project", "Foo_Bar")
        axi = self._axi(result)
        self.assertIs(axi.get("ok"), True, f"got {axi!r}")
        self.assertEqual(_registry_value_in(axi, "SANDESH_PROJECT"), "Foo_Bar", f"got {axi!r}")
        self.assertEqual(os.listdir(self.target), [])

    def test_override_is_rendered_into_the_env_instead_of_the_derived_value(self):
        result = _init(self.root, self.target, "--sandesh-project", "Foo_Bar")
        self.assertEqual(result.returncode, 0, f"stderr={result.stderr[-800:]!r}")
        text = (self.target / ".env").read_text(encoding="utf-8")
        self.assertEqual(_key_lines(text, "SANDESH_PROJECT"), ["SANDESH_PROJECT=Foo_Bar\n"],
                         f"§S2/AC: --sandesh-project overrides; .env={text!r}")

    def test_multi_setup_sandesh_task_names_the_override_and_its_address(self):
        """§S2/AC2 (C4 FIX F1): the multi-mode Sandesh setup task names
        SANDESH_PROJECT's value and address, not PROJECT_NAME.

        MIGRATED at CR-MDB-048 C2 RED (§S2; was
        ``test_multi_readme_sandesh_task_names_the_override_and_its_address``):
        the task is in the root ``AGENTS.md``'s ``## Setup`` section."""
        result = _init(self.root, self.target, "--sandesh-project", "Foo_Bar", mode="multi:2")
        self.assertEqual(result.returncode, 0, f"stderr={result.stderr[-800:]!r}")
        self.assertFalse((self.target / "docs" / "changes" / "README.md").exists(),
                         "CR-MDB-048 §S2: init writes no queue README")
        agents_md = (self.target / "AGENTS.md").read_text(encoding="utf-8")
        setup = md_section(agents_md, "## Setup")
        tasks = [line for line in setup.splitlines() if "Sandesh setup" in line]
        self.assertEqual(len(tasks), 1, agents_md)
        self.assertIn("(`Foo_Bar`, `Mainline - Foo_Bar`)", tasks[0])
        self.assertNotIn(NAME, tasks[0], "the task no longer names PROJECT_NAME")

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

    def test_a_dry_run_reports_the_key_to_fill(self):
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

    def test_an_illegal_sandesh_project_character_is_refused(self):
        for value in ("a=b", "a#b", 'a"b', "a'b", "a\u200bb", "a/b", "a\nb"):
            with self.subTest(value=value):
                self._refused("SANDESH_PROJECT", sandesh_project=value)

    def test_a_derived_sandesh_project_with_an_illegal_character_suggests_the_override(self):
        # MIGRATED at CR-MDB-123 (§S1): the name was "My#Project", whose default now drops
        # the `#` and derives the valid "MyProject"; a default that starts with a digit is the
        # derived value still refused, and the refusal still names the flag and the name.
        warnings = self._refused("SANDESH_PROJECT", name="1st#Project")
        self.assertIn("--sandesh-project", warnings)
        self.assertIn("1st#Project", warnings)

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

    def test_a_default_sandesh_id_that_is_empty_or_starts_with_a_digit_is_refused(self):
        # CR-MDB-123 §S1 / AC1: `1st-proj` defaults to `1stproj`, `---` to the empty id; each
        # is refused before the first write, naming --sandesh-project.
        for name in ("1st-proj", "---"):
            with self.subTest(name=name):
                warnings = self._refused("SANDESH_PROJECT", name=name)
                self.assertIn("--sandesh-project", warnings,
                              f"§S1: the refusal names the override; warnings={warnings!r}")

    def test_legal_values_still_render(self):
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

    def test_a_fixture_ask_key_is_required(self):
        target = self.root / "missing"
        rc, axi, err = self._run(self._fixture(), target, team_lead=None)
        self.assertEqual(rc, 2, f"stderr={err[-600:]!r}")
        self.assertIs(axi.get("ok"), False)
        warnings = " ".join(axi.get("warnings", []))
        self.assertIn("missing required value(s)", warnings)
        self.assertIn("--team-lead", warnings, "§S2: the required check names the ask flag")
        self.assertFalse(target.exists(), "refused before anything is written")

    def test_a_fixture_ask_key_is_validated_before_any_write(self):
        target = self.root / "invalid"
        rc, axi, err = self._run(self._fixture(), target, team_lead="Ada Lovelace")
        self.assertEqual(rc, 2, f"stderr={err[-600:]!r}")
        self.assertIs(axi.get("ok"), False)
        warnings = " ".join(axi.get("warnings", []))
        self.assertTrue("TEAM_LEAD" in warnings or "--team-lead" in warnings, warnings)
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

    def test_without_the_fixture_entries_nothing_extra_is_rendered(self):
        """Control: the same args against the real schema render no fixture key."""
        target = self.root / "control"
        rc, _axi, err = self._run(SCHEMA_PATH, target)
        self.assertEqual(rc, 0, f"stderr={err[-800:]!r}")
        text = (target / ".env").read_text(encoding="utf-8")
        self.assertEqual((_key_lines(text, "TEAM_LEAD"), _key_lines(text, "TEAM_CHANNEL")),
                         ([], []))
        self.assertEqual(_key_lines(text, "SANDESH_PROJECT"), [f"SANDESH_PROJECT={DERIVED_SANDESH}\n"])

    def test_an_unknown_rule_name_is_a_load_time_error(self):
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

    def test_an_entry_without_a_description_is_refused(self):
        fields = dict(_GOOD_ASK)
        del fields["description"]
        self._refused(fields, "TEAM_LEAD", "description")

    def test_an_entry_without_readers_is_refused(self):
        fields = dict(_GOOD_ASK)
        del fields["readers"]
        self._refused(fields, "TEAM_LEAD", "readers")

    def test_readers_that_are_not_a_list_of_strings_are_refused(self):
        self._refused({**_GOOD_ASK, "readers": '"fixture"'}, "TEAM_LEAD", "readers")

    def test_a_capture_entry_without_a_step_is_refused(self):
        fields = {k: v for k, v in _GOOD_ASK.items() if k != "flag"}
        self._refused({**fields, "source": '"capture"'}, "TEAM_LEAD", "step")

    def test_an_override_not_starting_with_dashes_is_refused(self):
        fields = {k: v for k, v in _GOOD_ASK.items() if k != "flag"}
        fields.update(source='"derive"', rule='"remove_whitespace"',
                      inputs='["PROJECT_NAME"]', override='"team-lead"')
        self._refused(fields, "TEAM_LEAD", "override")

    def test_a_non_boolean_required_is_refused(self):
        self._refused({**_GOOD_ASK, "required": '"yes"'}, "TEAM_LEAD", "required")

    def test_a_derive_input_neither_a_key_nor_an_init_input_is_refused_at_load_time(self):
        fields = {k: v for k, v in _GOOD_ASK.items() if k != "flag"}
        fields.update(source='"derive"', rule='"remove_whitespace"',
                      inputs='["no_such_input_r43"]')
        self._refused(fields, "TEAM_LEAD", "inputs", "no_such_input_r43")

    def test_an_env_local_key_scoped_to_sub_projects_is_refused(self):
        self._refused({**_GOOD_ASK, "file": '".env.local"', "scope": '"root+sub"'},
                      "TEAM_LEAD", ".env.local", "root+sub")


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


# ------------------------------------------------------------------ C4 FIX F10 ----

class EmitPlanTakesTheResolvedRegistryTest(unittest.TestCase):
    """C4 FIX F10 — ``_emit_plan`` has no schema fallback of its own: its
    one production caller, ``run_init``, always passes the schema and the
    registry it resolved in validation."""

    def test_schema_and_registry_are_required_keywords(self):
        params = inspect.signature(scaffold._emit_plan).parameters
        for name in ("schema", "registry"):
            with self.subTest(param=name):
                self.assertIs(params[name].default, inspect.Parameter.empty,
                              f"_emit_plan({name}=...) has a dead default")


class AgentsMdRenderersRequireTheKnowledgeCategoryTest(unittest.TestCase):
    """CR-MDB-088 §S1.3 / AC-S1 "the texts": ``_render_agents_md`` and
    ``_render_sub_agents_md`` take ``knowledge_category`` with no default, and render the
    lean-ctx section unconditionally."""

    def test_neither_renderer_defaults_the_knowledge_category(self):
        for renderer in (scaffold._render_agents_md, scaffold._render_sub_agents_md):
            with self.subTest(renderer=renderer.__name__):
                params = inspect.signature(renderer).parameters
                self.assertIn("knowledge_category", params)
                self.assertIs(params["knowledge_category"].default, inspect.Parameter.empty,
                              f"{renderer.__name__}(knowledge_category=...) has a default")

    def test_the_sub_renderer_refuses_a_call_without_the_category(self):
        with self.assertRaises(TypeError) as ctx:
            scaffold._render_sub_agents_md(NAME, "a", TOKEN, ACRONYM)  # pyright: ignore[reportCallIssue]
        self.assertIn("knowledge_category", str(ctx.exception))

    def test_the_sub_renderer_renders_the_section_for_the_category_it_is_given(self):
        text = scaffold._render_sub_agents_md(NAME, "a", TOKEN, ACRONYM, "kb-sub")
        headings = [ln for ln in text.splitlines() if ln.startswith("## lean-ctx")]
        self.assertEqual(len(headings), 1, text)
        self.assertIn("`kb-sub`", md_section(text, "## lean-ctx"))


class SchemaReadersAndSkillKeyListTest(unittest.TestCase):
    """C4 FIX F10 — SANDESH_PROJECT's readers name only real readers today
    (a reader still to come is marked pending), and the model-b skill's
    §4.1 key list names every schema key."""

    def test_sandesh_project_readers_are_init_and_the_bootstrap_shutdown_skills(self):
        # MIGRATED PIN (CR-MDB-041 \u00a7S4): was test_sandesh_project_readers_are_real_or_marked_pending;
        # the two skills now read the key, so a reader is init or those skills, pending or not
        # (SchemaReadersTest in tests.test_bootstrap_shutdown_registry, deleted 2026-12-19, forbade
        # "pending").
        readers = _entries_by_name()["SANDESH_PROJECT"]["readers"]
        self.assertTrue(any(r.startswith("modelb-axi init") for r in readers), readers)
        for reader in readers:
            with self.subTest(reader=reader):
                self.assertTrue(
                    reader.startswith("modelb-axi init")
                    or ("bootstrap" in reader and "shutdown" in reader),
                    f"a reader is init or the bootstrap/shutdown skills: {reader!r}")

    def test_the_model_b_skill_key_list_names_every_schema_key(self):
        text = (REPO_ROOT / "skills-src" / "model-b" / "SKILL.md").read_text(encoding="utf-8")
        section = text.split("## 4. ", 1)[1].split("\n## ", 1)[0]
        item = next(line for line in section.splitlines()
                    if line.startswith("1. **Naming registry"))
        # MIGRATED at CR-MDB-068 C3 RED (§S8): every schema key, RELEASE_TARGETS included
        # (was SKILL_LISTED_KEYS).
        self.assertEqual(sorted(k for k in SCHEMA_KEYS if f"`{k}`" not in item), [],
                         "§4.1 names every key the schema declares")

    def test_the_model_b_skill_knowledge_category_entry_says_every_project_carries_it(self):
        """CR-MDB-088 §S1.6 / AC-S1 "the texts": §4.1's ``KNOWLEDGE_CATEGORY`` entry says
        every project carries the key — no "only when" — and names the knowledge-store
        capability and no lean-ctx tool (DN §D18)."""
        text = (REPO_ROOT / "skills-src" / "model-b" / "SKILL.md").read_text(encoding="utf-8")
        section = text.split("## 4. ", 1)[1].split("\n## ", 1)[0]
        item = next(line for line in section.splitlines()
                    if line.startswith("1. **Naming registry"))
        entry = registry_entry(item, "KNOWLEDGE_CATEGORY")
        self.assertEqual(knowledge_entry_findings(entry), [], entry)


def registry_entry(item: str, key: str) -> str:
    """The ``` `KEY` (...) ``` entry of ``key`` in the model-b skill's §4.1 key list: the key
    and its parenthesised text, to the matching close; empty when the key has no entry."""
    start = item.find(f"`{key}` (")
    if start == -1:
        return ""
    depth = 0
    for i in range(item.index("(", start), len(item)):
        depth += {"(": 1, ")": -1}.get(item[i], 0)
        if depth == 0:
            return item[start:i + 1]
    return item[start:]


def knowledge_entry_findings(entry: str) -> list[str]:
    """What the ``KNOWLEDGE_CATEGORY`` entry gets wrong of CR-MDB-088 §S1.6."""
    found = []
    if not entry:
        return ["no entry"]
    if re.search(r"(?i)\bonly when\b", entry):
        found.append("conditional: only when")
    if not re.search(r"(?i)\bevery\b.{0,40}\bproject", entry):
        found.append("does not say every project carries it")
    if not re.search(r"(?i)\bknowledge[- ]store\b", entry):
        found.append("does not name the knowledge-store capability")
    if re.search(r"(?i)lean[-_]ctx|(?<![\w])ctx_[a-z_]+", entry):
        found.append("names lean-ctx")
    return found


class KnowledgeEntryDetectorTest(unittest.TestCase):
    """CR-MDB-088 §S1.6: :func:`registry_entry` and :func:`knowledge_entry_findings`, proved
    both ways on synthetic text."""

    ITEM = ("1. **Naming registry:** ... `SANDESH_PROJECT` (the id (derived)), "
            "`KNOWLEDGE_CATEGORY` ({body}), `SANDESH_ADDRESS` (the address).")
    GOOD = ("every project carries it: the knowledge-store category of the project's execution "
            "knowledge, derived as `<PROJECT_TOKEN>-workflow` unless `init --knowledge-category` "
            "sets it")

    def test_the_entry_runs_to_its_matching_close(self):
        entry = registry_entry(self.ITEM.format(body="a (nested) b"), "KNOWLEDGE_CATEGORY")
        self.assertEqual(entry, "`KNOWLEDGE_CATEGORY` (a (nested) b)")
        self.assertEqual(registry_entry("no keys here", "KNOWLEDGE_CATEGORY"), "")

    def test_the_good_entry_has_no_finding(self):
        entry = registry_entry(self.ITEM.format(body=self.GOOD), "KNOWLEDGE_CATEGORY")
        self.assertEqual(knowledge_entry_findings(entry), [])

    def test_todays_conditional_and_a_lean_ctx_tool_are_found(self):
        for body, finding in (
            ("written only when the installation records its knowledge-store tool present: "
             "every project's category", "conditional: only when"),
            (self.GOOD.replace("every project carries it", "a project may carry it"),
             "does not say every project carries it"),
            (self.GOOD.replace("knowledge-store category", "category"),
             "does not name the knowledge-store capability"),
            (self.GOOD + ", kept through `ctx_knowledge`", "names lean-ctx"),
        ):
            with self.subTest(finding=finding):
                entry = registry_entry(self.ITEM.format(body=body), "KNOWLEDGE_CATEGORY")
                self.assertIn(finding, knowledge_entry_findings(entry))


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

# MIGRATED at CR-MDB-068 C3 RED (§S8): the rendered release workflow's parts and scripts
# ship too (was the three roots without workflows-src).
# MIGRATED (CR-MDB-085 §S6.1): the stack skills' sources (generator/skills) ship too.
GATE_ROOTS = ("skills-src", "generator/templates", "hooks-src", "workflows-src",
              "generator/skills")
HANDOVER_MD = REPO_ROOT / "skills-src" / "CRUCIBLE-HANDOVER.md"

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

#: Names that match the registry-key shape in the shipped trees but are NOT
#: project-registry keys — runtime environment, tool configuration or example
#: text. Every entry is matched in today's tree (a stale entry would hide a
#: future registry key of the same name).
NOT_REGISTRY_KEYS = {
    # hook escape hatches — per-command environment, read by the hook scripts
    "ALLOW_RAW_CARGO": "block-direct-cargo-test escape hatch (per-command env)",
    "ALLOW_RAW_MVN": "block-direct-mvn-test escape hatch (per-command env)",
    "ALLOW_RAW_PYTHON": "block-direct-python-test escape hatch (per-command env)",
    "ALLOW_RAW_BUN": "block-direct-bun-test escape hatch (per-command env)",
    "ALLOW_RAW_GIT_FLOW": "block-raw-git-flow escape hatch (per-command env)",
    "ALLOW_WRITE_OUTSIDE_WORKTREE": "block-write-outside-worktree escape hatch (env)",
    # Crucible client configuration — optional `.env` keys Crucible's clients own
    "CRUCIBLE_MAVEN_DIR": "Crucible mvn client config (non-root pom), Crucible's contract",
    "CRUCIBLE_COMPOSE_FILE": "Crucible mvn client config (compose e2e), Crucible's contract",
    "CRUCIBLE_DOCKER_SERVICES": "Crucible mvn client config (compose e2e), Crucible's contract",
    "CRUCIBLE_BIND_MOUNT_PATHS": "Crucible mvn client config (bind mounts), Crucible's contract",
    "CRUCIBLE_COVERAGE_PROFILE": "Crucible mvn client config (JaCoCo profile), Crucible's contract",
    "MVN_CRUCIBLE_PROJECT_DIR": "Crucible mvn client --project-dir env override",
    "RUST_CRUCIBLE_PROJECT_DIR": "Crucible rust client --project-dir env override",
    # CR-MDB-084 §S3.1: the arduino client reads its board, CLI and directory from its environment
    "ARDUINO_FQBN": "Crucible arduino client config (the board's FQBN), Crucible's contract",
    "ARDUINO_CLI": "Crucible arduino client config (the arduino-cli command), Crucible's contract",
    "ARDUINO_CRUCIBLE_PROJECT_DIR": "Crucible arduino client config (--project-dir env "
                                    "override), Crucible's contract",
    # CR-MDB-063 §S6: the bootstrap step resolves the test interpreter as the python client does
    "PY_CRUCIBLE_PROJECT_DIR": "Crucible python client --project-dir env override (bootstrap)",
    "PY_CRUCIBLE_PYTHON": "Crucible python client --python env override (bootstrap)",
    # third-party tool environment
    "CARGO_BUILD_JOBS": "cargo's parallelism env var (rust memory template)",
    "DOCKER_HOST": "Docker/Podman socket env var (java testing template)",
    "TESTCONTAINERS_RYUK_DISABLED": "Testcontainers env var (java testing template)",
    "MAVEN_OPTS": "Maven JVM options env var (java maven template)",
    "UID": "shell user id in a compose `user:` example (rust template)",
    "GID": "shell group id in a compose `user:` example (rust template)",
    # example / placeholder text
    "COMMIT": "enum-variant example in cr-authoring's AC-precision guidance",
    "ROLLBACK": "enum-variant example in cr-authoring's AC-precision guidance",
    "VAR": "generic `VAR=value` wording in the block-direct-*-test hook docstrings",
    # runtime names the widened detector (C4 FIX F3: `$KEY`, `${KEY}`,
    # environ reads) matches — none is a project-registry key
    "ARGUMENTS": "the harness's skill-argument substitution (`$ARGUMENTS`, bootstrap skill)",
    "USER": "the shell login name in `loginctl enable-linger $USER` (java testing template)",
    "TMPDIR": "the POSIX temp-dir env var (block-write-outside-worktree scratch rule)",
    "WF_TRACK": "worktree-flow.py's per-session track-label env var (rust orchestration template)",
    "WF_WORKTREE_ROOT": "the dispatch worktree root exported to block-write-outside-worktree",
    "MODELB_HOME": "the Model B installation home (installer env), read by ambient-board-status",
    "MODELB_STATUS_CMD": "ambient-board-status's feed-command override (env)",
    # MIGRATED at CR-MDB-068 C3 RED (§S8): the runner's and the rendered workflow's runtime
    # names in workflows-src/ (GATE_ROOTS gained it) — none is a project-registry key.
    # GH_TOKEN and NODE_AUTH_TOKEN, which the spec also lists, are NOT entered: workflows-src
    # sets them only as YAML ``env:`` keys (``GH_TOKEN: ${{ … }}``), a form no detector of
    # _registry_names_named matches, so no shipped text names them and the stale-name rule
    # (test_the_allowlist_holds_no_schema_key_and_no_stale_name) would refuse them.
    "GITHUB_OUTPUT": "GitHub Actions step-output file (rendered create-release tag step)",
    "GITHUB_REF": "GitHub Actions pushed ref (rendered publish guard)",
    "GITHUB_REF_NAME": "GitHub Actions ref name (rendered rehearse stamp step)",
    "GITHUB_RUN_NUMBER": "GitHub Actions run number (rendered rehearse stamp step)",
    "GITHUB_SHA": "GitHub Actions commit sha (rendered publish guard)",
    "GITHUB_WORKSPACE": "GitHub Actions checkout dir (rendered CHANGELOG.md copy step)",
    "RUNNER_TEMP": "GitHub Actions runner temp dir (rendered create-release step)",
    "TAG": "the version tag a rendered step reads from its env (create-release)",
    # MIGRATED at CR-MDB-071 (§S3): publish-crates's first-publish token, named on lines the
    # detector reads as about the registry through "REGISTRY" in the secret's own name. No
    # MAVEN_* name is entered: no line naming one mentions a .env, the registry or project
    # settings, so the detector never matches one (and the stale-name rule would refuse it).
    "CARGO_FIRST_TOKEN": "publish-crates's job env: the first-publish token, empty once trusted",
    "CARGO_REGISTRY_TOKEN": "the crates first-publish repository secret (publish-crates, setup)",
    # MIGRATED at CR-MDB-114 (§S3.1, §S5): the header's arduino ci-setup paragraph and python's
    # cache step and hermetic test command name these runtime names.
    "GITHUB_ENV": "GitHub Actions file variable a step exports later steps' env through (header)",
    # MIGRATED at CR-MDB-114 (VERIFY N1): the header's arduino ci-setup paragraph names it too.
    "GITHUB_PATH": "GitHub Actions file variable a step adds later steps' PATH through (header)",
    "UV_CACHE_DIR": "uv's cache directory (rendered test-python cache and hermetic test steps)",
    # MIGRATED at CR-MDB-114 (§S3): the maven test job's online and hermetic verify name the
    # wrapper's home under $RUNNER_TEMP.
    "MAVEN_USER_HOME": "the Maven wrapper's distribution home (rendered maven test job)",
    # MIGRATED at CR-MDB-061 (§S8): the chrome-devtools-axi tool environment the
    # chrome-ui-relay skill sets on every call (`CHROME_DEVTOOLS_AXI_SESSION=<PROJECT_TOKEN>`,
    # a line naming the registry's `.env`). CHROME_DEVTOOLS_AXI_PORT is NOT entered: the skill
    # never assigns it, so the detector never matches it (and the stale-name rule would refuse it).
    "CHROME_DEVTOOLS_AXI_AUTO_CONNECT": "chrome-devtools-axi tool env: attach to the running "
                                        "Chrome (chrome-ui-relay skill)",
    # MIGRATED at CR-MDB-061 (§S8)
    "CHROME_DEVTOOLS_AXI_SESSION": "chrome-devtools-axi tool env: the per-project bridge "
                                   "session name (chrome-ui-relay skill)",
    # MIGRATED at CR-MDB-076 (§S4): the bridge wait the chrome-ui-relay skill sets on every call
    # (`CHROME_DEVTOOLS_AXI_BRIDGE_TIMEOUT_MS=120000`, in its code spans and fenced calls).
    "CHROME_DEVTOOLS_AXI_BRIDGE_TIMEOUT_MS": "chrome-devtools-axi tool env: the bridge start-up "
                                             "wait, 120000 ms (chrome-ui-relay skill)",
    # CR-MDB-082 (§S7.1): the gate reports ORCHESTRATOR_LABEL in bootstrap's board follow-ups.
    "ORCHESTRATOR_LABEL": "the retired key bootstrap unsets from the board",
}
#: CR-MDB-076 §S4: the one name :data:`NOT_REGISTRY_KEYS` gained for the chrome-ui-relay skill.
CHROME_UI_RELAY_BRIDGE_WAIT_NAME = "CHROME_DEVTOOLS_AXI_BRIDGE_TIMEOUT_MS"
#: CR-MDB-068 §S8 — the names :data:`NOT_REGISTRY_KEYS` gained for ``workflows-src/``.
# MIGRATED at CR-MDB-071 (§S3): CARGO_FIRST_TOKEN and CARGO_REGISTRY_TOKEN join.
# MIGRATED at CR-MDB-114 (§S3.1, §S5): GITHUB_ENV and UV_CACHE_DIR join.
# MIGRATED at CR-MDB-114 (§S3): MAVEN_USER_HOME joins.
# MIGRATED at CR-MDB-114 (VERIFY N1): GITHUB_PATH joins.
WORKFLOW_RUNTIME_NAMES = frozenset({
    "GITHUB_OUTPUT", "GITHUB_REF", "GITHUB_REF_NAME", "GITHUB_RUN_NUMBER", "GITHUB_SHA",
    "GITHUB_WORKSPACE", "RUNNER_TEMP", "TAG", "CARGO_FIRST_TOKEN", "CARGO_REGISTRY_TOKEN",
    "GITHUB_ENV", "UV_CACHE_DIR", "MAVEN_USER_HOME", "GITHUB_PATH",
})

#: Real projects, derived from this repo's own records (docs/, audits/,
#: archive/, AGENTS.md; proved by RealProjectSetIsDerivedFromTheRecordsTest):
#: Sandesh ids from `Mainline - ModelB`, `Mainline - Crucible`, `Mainline - Nai`,
#: `Mainline - Sandesh`, `Track N - Nai`; `Roundhouse` the umbrella; `Valmik`
#: (CR-MDB-041/042); `Switchyard` the Roundhouse routing layer (C4 FIX F4).
REAL_SANDESH_PROJECTS = ("ModelB", "Roundhouse", "Crucible", "Nai", "Sandesh", "Valmik",
                         "Switchyard")
#: Their tokens — the lower-case short names (`PROJECT_TOKEN=modelb`).
REAL_PROJECT_TOKENS = tuple(name.lower() for name in REAL_SANDESH_PROJECTS)
#: Real acronyms, each recorded as a `CR-<ACRONYM>-NNN` id. `MB` (Model B's
#: retired acronym) is left out: as a bare word it is a unit ("2 MB"). `CF` and
#: `SH` occur only as example CR ids in shipped skills, never in the records.
REAL_PROJECT_ACRONYMS = ("MDB", "MODELB", "RND", "CRU", "NAI", "SAN", "SHE", "SY", "OA")
#: Real remote owners (`REPO_OWNER=antojk` in AGENTS.md; the work account the
#: git-workflow skill named).
REAL_REPO_OWNERS = ("antojk", "Antojk71")


def _alt(words) -> str:
    return "|".join(map(re.escape, sorted(set(words), key=len, reverse=True)))


_REAL = _alt(REAL_SANDESH_PROJECTS)
_SANDESH_ADDRESS_RE = re.compile(
    r"\b(?:Mainline|Track\s+\S+)\s+-\s+(" + _REAL + r")(?![A-Za-z0-9_])")
_SANDESH_PROJECT_FLAG_RE = re.compile(
    r"--project(?:\s+|=)[\"']?(" + _REAL + r")(?![A-Za-z0-9_])")
#: A real name, token or owner in prose as a project's identity: right after
#: `token`, `acronym`, `project name`, `named`, `owner` or `account`, or after
#: `project` when set off as code, bold or a quote (`project `ModelB``, never
#: "the project Sandesh note" nor the `--project` flag, matched above).
_REAL_IDENTITY = _alt(REAL_SANDESH_PROJECTS + REAL_PROJECT_TOKENS + REAL_REPO_OWNERS)
_IDENTITY_PROSE_RE = re.compile(
    r"(?<![-\w])(?:(?:token|acronym|project\s+name|named|owner|account)\b[\s:=*`\"']*"
    r"|project\s*[:=]?\s*[`*\"']+)(" + _REAL_IDENTITY + r")(?![A-Za-z0-9_-])")
#: An orchestrator label of a real project: `vidushi-mdb`, `Mainline-modelb`.
_REAL_LABEL_RE = re.compile(
    r"\b(?:vidushi|Mainline)-("
    + _alt(REAL_PROJECT_TOKENS + REAL_SANDESH_PROJECTS
           + tuple(a.lower() for a in REAL_PROJECT_ACRONYMS))
    + r")(?![A-Za-z0-9_-])")
#: A real acronym as a word — never inside a CR id (`CR-MDB-043`, `CR-RND`),
#: which is a provenance citation, not a project value.
_REAL_ACRONYM_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?<!CR-)(" + _alt(REAL_PROJECT_ACRONYMS) + r")(?![A-Za-z0-9_])")
#: A real remote owner as a word (`github.com-antojk` included).
_REAL_OWNER_RE = re.compile(
    r"(?<![A-Za-z0-9_])(" + _alt(REAL_REPO_OWNERS) + r")(?![A-Za-z0-9_])")
_UUID_RE = re.compile(
    r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}"
    r"-[0-9A-Fa-f]{12}(?![0-9A-Fa-f])")
#: A schema field whose NAME says it carries a value.
VALUE_LIKE_FIELDS = frozenset({"value", "default", "example", "examples", "sample"})


def _imported_crucible_bundles() -> frozenset:
    """The imported roster, read from the provenance record's "Bundles imported"
    list — the single place it is declared."""
    text = HANDOVER_MD.read_text(encoding="utf-8")
    section = text.split("## Bundles imported", 1)[1].split("\n## ", 1)[0]
    return frozenset(re.findall(r"^- `(crucible-[a-z-]+)`\s*$", section, re.MULTILINE))


#: The provenance record names the deliberately NOT-imported agent-protocol bundle (Option B) --
#: a record, not a consumer. (Until 2026-12-19 this was ``GREP_GATE_EXEMPT`` on
#: test_crucible_skill's ``CrucibleSkillS5Test``, a module deleted then.)
GREP_GATE_EXEMPT = ("CRUCIBLE-HANDOVER.md",)

#: The no-project-value gate's provenance exemption: the SAME file
#: test_client_path_anchoring.PROVENANCE_EXEMPTION named (that module was deleted 2026-12-19) — a record at the
#: skills-src root, not a bundle, never deployed, naming real Sandesh
#: addresses as history.
PROVENANCE_RECORDS = frozenset(
    f"skills-src/{name}"
    for name in GREP_GATE_EXEMPT
)


def _shipped_files(exempt: frozenset = frozenset()) -> list[tuple[str, str]]:
    """``(repo-relative path, text)`` of every shipped file under GATE_ROOTS,
    minus Crucible's imported bundles, ``__pycache__`` and ``exempt``."""
    bundles = _imported_crucible_bundles()
    out = []
    for root in GATE_ROOTS:
        for path in sorted((REPO_ROOT / root).rglob("*")):
            rel = path.relative_to(REPO_ROOT)
            if not path.is_file() or "__pycache__" in rel.parts:
                continue
            if rel.parts[0] == "skills-src" and len(rel.parts) > 2 and rel.parts[1] in bundles:
                continue
            if rel.as_posix() in exempt:
                continue
            out.append((rel.as_posix(), path.read_text(encoding="utf-8")))
    return out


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


def _undeclared_registry_names(files, declared, allowlist) -> list[str]:
    """``path:line NAME`` for every named registry key neither declared in the
    schema nor allowlisted as a non-registry name."""
    return [
        f"{path}:{line} {name}"
        for path, text in files
        for line, name in _registry_names_named(path, text)
        if name not in declared and name not in allowlist
    ]


def _is_placeholder(value: str) -> bool:
    """Empty, quoted-empty, an ``<angle>`` placeholder, or a ``$reference``
    (a value read from elsewhere, not a literal)."""
    bare = value.strip("\"'")
    return (bare == "" or (bare.startswith("<") and bare.endswith(">"))
            or bare.startswith("$"))


def _project_value_findings(path: str, text: str, keys) -> list[str]:
    """``path:line: reason`` for every literal project value in ``text``: a
    schema key assigned a non-placeholder value (``KEY=value`` or YAML-style
    ``KEY: value``), a UUID-shaped project key, a real project's Sandesh
    address or ``--project`` id, a real name/token/owner given as a
    project's identity, a real orchestrator label, a real acronym (CR ids
    exempt) or a real remote owner (§S3, C4 FIX F4)."""
    alternation = "|".join(map(re.escape, sorted(keys)))
    assign = re.compile(
        r"(?<![A-Za-z0-9_$])(" + alternation
        + r")=(\"[^\"\n]*\"|'[^'\n]*'|[^\s`'\",;)]*)")
    yaml = re.compile(
        r"(?<![A-Za-z0-9_$`])(" + alternation
        + r"):[ \t]+(\"[^\"\n]*\"|'[^'\n]*'|[^\s`'\",;)]+)[ \t`]*$")
    out = []
    for number, line in enumerate(text.splitlines(), 1):
        for regex in (assign, yaml):
            for m in regex.finditer(line):
                if not _is_placeholder(m.group(2)):
                    out.append(f"{path}:{number}: {m.group(1)} assigned {m.group(2)!r}")
        out.extend(f"{path}:{number}: UUID {m.group(0)}" for m in _UUID_RE.finditer(line))
        for regex in (_SANDESH_ADDRESS_RE, _SANDESH_PROJECT_FLAG_RE):
            out.extend(f"{path}:{number}: Sandesh id {m.group(0)!r}"
                       for m in regex.finditer(line))
        for kind, regex in (("project identity", _IDENTITY_PROSE_RE),
                            ("orchestrator label", _REAL_LABEL_RE),
                            ("acronym", _REAL_ACRONYM_RE),
                            ("remote owner", _REAL_OWNER_RE)):
            out.extend(f"{path}:{number}: {kind} {m.group(0)!r}"
                       for m in regex.finditer(line))
    return out


def _schema_value_fields(entries: list[dict]) -> list[str]:
    """``KEY.field`` for every field outside §S1 or named like a value."""
    return [
        f"{entry.get('name')}.{field}"
        for entry in entries for field in sorted(entry)
        if field not in S1_FIELDS or field in VALUE_LIKE_FIELDS
    ]


class RegistryKeyDetectorTest(unittest.TestCase):
    """§S3 gate 1's detector: what counts as a registry key NAMED — proved on
    synthetic texts, so the gate can fail."""

    def _names(self, path: str, text: str) -> list[tuple[int, str]]:
        return _registry_names_named(path, text)

    def test_an_assignment_in_a_fenced_block_is_named(self):
        text = "Prose.\n```\nTEAM_LEAD=alice\n```\n"
        self.assertEqual(self._names("fixture.md", text), [(3, "TEAM_LEAD")])

    def test_an_assignment_in_inline_code_is_named(self):
        self.assertEqual(self._names("fixture.md", "Write `TEAM_LEAD=` first.\n"),
                         [(1, "TEAM_LEAD")])

    def test_an_env_style_name_on_a_dotenv_or_registry_line_is_named(self):
        text = ("Set TEAM_LEAD in `.env`.\n"
                "The naming registry holds BUDGET_CODE too.\n"
                "Local overlay `.env.local` carries SECRET_TOKEN.\n")
        self.assertEqual(self._names("fixture.md", text),
                         [(1, "TEAM_LEAD"), (2, "BUDGET_CODE"), (3, "SECRET_TOKEN")])

    def test_an_extensionless_script_is_code_throughout(self):
        text = '"""Docstring: set TEAM_LEAD=1 to skip."""\n'
        self.assertEqual(self._names("hooks-src/scripts/x", text), [(1, "TEAM_LEAD")])

    def test_runtime_names_in_prose_and_comparisons_are_not_named(self):
        # MIGRATED PIN (C4 FIX F3, amended §S3): this test also pinned
        # `os.environ.get("TMPDIR_ROOT")` and `${HOME_DIR}` as NOT named; the
        # amended §S3 makes both forms names (see the tests below).
        clean = (
            "The WORKFLOW_CYCLE variable is exported by the harness.\n"
            "Outside code, FOO_BAR=1 in prose is not an assignment.\n"
            "NEVER read the ONCE-declared value.\n"
            "`WORKFLOW_CYCLE` is exported by the harness.\n"
        )
        self.assertEqual(self._names("fixture.md", clean), [])
        script = "if MODE_FLAG==1: pass\n"
        self.assertEqual(self._names("hooks-src/scripts/x", script), [])

    def test_an_inline_code_name_on_a_project_settings_line_is_named(self):
        self.assertEqual(
            self._names("fixture.md", "Read `TEAM_LEAD` from the project settings.\n"),
            [(1, "TEAM_LEAD")])
        self.assertEqual(self._names("fixture.md", "Set the `OWNER` key in `.env`.\n"),
                         [(1, "OWNER")], "a name without an underscore, as inline code")

    def test_a_dollar_reference_is_named_in_code_and_prose(self):
        text = ('```\nsandesh inbox --project "$TEAM_LEAD"\necho ${BUDGET_CODE}\n```\n'
                "Pass `$SECRET_TOKEN` through.\n")
        self.assertEqual(self._names("fixture.md", text),
                         [(2, "TEAM_LEAD"), (3, "BUDGET_CODE"), (5, "SECRET_TOKEN")])

    def test_an_environ_read_in_a_hook_script_is_named(self):
        script = ("a = os.environ.get('TEAM_LEAD')\n"
                  'b = os.environ["BUDGET_CODE"]\n'
                  "c = os.getenv('SECRET_TOKEN', '')\n"
                  'x = os.environ.get("TMPDIR_ROOT", "")\n'
                  "y = f'${HOME_DIR}'\n")
        self.assertEqual(self._names("hooks-src/scripts/x", script),
                         [(1, "TEAM_LEAD"), (2, "BUDGET_CODE"), (3, "SECRET_TOKEN"),
                          (4, "TMPDIR_ROOT"), (5, "HOME_DIR")])

    def test_a_name_inside_a_longer_identifier_is_not_the_shorter_key(self):
        self.assertEqual(self._names("fixture.md", "`MY_PROJECT_NAME=x`\n"),
                         [(1, "MY_PROJECT_NAME")])

    def test_the_gate_flags_an_undeclared_key_and_passes_declared_and_allowlisted(self):
        files = [("fixture.md", "```\nTEAM_LEAD=alice\nPROJECT_NAME=\n"
                                "ALLOW_RAW_CARGO=1\n```\n")]
        self.assertEqual(
            _undeclared_registry_names(files, SCHEMA_KEYS, NOT_REGISTRY_KEYS),
            [at_line("fixture.md", 2) + " TEAM_LEAD"])
        clean = [("fixture.md", "`PROJECT_NAME=` and `ALLOW_RAW_MVN=1`\n")]
        self.assertEqual(
            _undeclared_registry_names(clean, SCHEMA_KEYS, NOT_REGISTRY_KEYS), [])


class RegistryKeysDeclaredGateTest(unittest.TestCase):
    """§S3 gate 1: every registry key named in the shipped skills (Crucible's
    imported bundles exempt), templates and hooks is declared in the schema."""

    @classmethod
    def setUpClass(cls):
        cls.files = _shipped_files()
        cls.declared = frozenset(_entries_by_name())
        cls.named = {name for path, text in cls.files
                     for _, name in _registry_names_named(path, text)}

    def test_the_scan_reads_every_root_and_skips_the_imported_bundles(self):
        bundles = _imported_crucible_bundles()
        self.assertEqual(len(bundles), 6, f"imported roster parsed as {sorted(bundles)}")
        paths = [p for p, _ in self.files]
        for root in GATE_ROOTS:
            self.assertTrue(any(p.startswith(root + "/") for p in paths), root)
        self.assertEqual([p for p in paths if p.split("/")[1] in bundles], [])
        self.assertIn("PROJECT_NAME", self.named,
                      "the model-b skill's naming registry names PROJECT_NAME")

    def test_every_named_registry_key_is_declared_in_the_schema(self):
        self.assertEqual(
            _undeclared_registry_names(self.files, self.declared, NOT_REGISTRY_KEYS), [],
            "§S3: a registry key named in shipped text is not declared in "
            "modelb_axi/project_schema.toml (declare it, or allowlist a runtime name "
            "in NOT_REGISTRY_KEYS with its reason)",
        )

    def test_the_allowlist_holds_no_schema_key_and_no_stale_name(self):
        self.assertEqual(sorted(set(NOT_REGISTRY_KEYS) & self.declared), [])
        self.assertEqual(sorted(set(NOT_REGISTRY_KEYS) - self.named), [],
                         "allowlisted names no shipped text matches any more")
        for name, reason in NOT_REGISTRY_KEYS.items():
            self.assertRegex(name, r"^" + _KEY_SHAPE + r"$")
            self.assertTrue(reason.strip(), f"{name} carries no reason")

    def test_workflows_src_is_scanned_and_needs_exactly_its_runtime_names(self):
        # CR-MDB-068 §S8: GATE_ROOTS reaches workflows-src, and the names NOT_REGISTRY_KEYS gained
        # for it are exactly the ones its text names (proved by taking them back out).
        workflows = [(p, t) for p, t in self.files if p.startswith("workflows-src/")]
        paths = [p for p, _ in workflows]
        self.assertIn("workflows-src/release/create-release.yml", paths)
        self.assertIn("workflows-src/stamp_version.py", paths)
        before = {k: v for k, v in NOT_REGISTRY_KEYS.items() if k not in WORKFLOW_RUNTIME_NAMES}
        named = {line.rsplit(" ", 1)[1]
                 for line in _undeclared_registry_names(workflows, self.declared, before)}
        self.assertEqual(sorted(named), sorted(WORKFLOW_RUNTIME_NAMES),
                         "without the additions the gate names exactly them in workflows-src")
        self.assertEqual(_undeclared_registry_names(workflows, self.declared, NOT_REGISTRY_KEYS), [])
        self.assertLessEqual(WORKFLOW_RUNTIME_NAMES, set(NOT_REGISTRY_KEYS))
        self.assertEqual(_undeclared_registry_names(
            [("workflows-src/release/x.yml", 'run: echo "$TEAM_LEAD" "$GITHUB_SHA"\n')],
            self.declared, NOT_REGISTRY_KEYS),
            [at_line("workflows-src/release/x.yml", 1) + " TEAM_LEAD"],
            "a YAML part is code throughout: an undeclared key is caught, a runtime name is not")


class ChromeUiRelayBridgeWaitNameTest(unittest.TestCase):
    """CR-MDB-076 §S4: :data:`NOT_REGISTRY_KEYS` gains exactly one entry, the bridge wait the
    chrome-ui-relay skill sets on every call, and the registry-key detector flags it in the skill's
    code spans and fenced calls — the only name the skill adds beyond the prior allowlist."""

    PATH = "skills-src/chrome-ui-relay/SKILL.md"

    @staticmethod
    def _flagged(text: str, allowlist) -> list[str]:
        return sorted({line.rsplit(" ", 1)[1] for line in _undeclared_registry_names(
            [(ChromeUiRelayBridgeWaitNameTest.PATH, text)], SCHEMA_KEYS, allowlist)})

    @staticmethod
    def _before() -> dict:
        return {k: v for k, v in NOT_REGISTRY_KEYS.items() if k != CHROME_UI_RELAY_BRIDGE_WAIT_NAME}

    def test_the_allowlist_gained_exactly_the_bridge_wait_among_the_tools_names(self):
        self.assertEqual(sorted(k for k in NOT_REGISTRY_KEYS if k.startswith("CHROME_DEVTOOLS_AXI_")),
                         ["CHROME_DEVTOOLS_AXI_AUTO_CONNECT", CHROME_UI_RELAY_BRIDGE_WAIT_NAME,
                          "CHROME_DEVTOOLS_AXI_SESSION"])
        self.assertTrue(NOT_REGISTRY_KEYS[CHROME_UI_RELAY_BRIDGE_WAIT_NAME].strip())

    def test_the_detector_flags_only_the_bridge_wait_in_the_spec_worded_sample(self):
        sample = CONFORMING_SAMPLE
        self.assertEqual(self._flagged(sample, self._before()), [CHROME_UI_RELAY_BRIDGE_WAIT_NAME])
        self.assertEqual(self._flagged(sample, NOT_REGISTRY_KEYS), [])

    def test_the_detector_flags_the_bridge_wait_on_a_fenced_call(self):
        call = ("```bash\nCHROME_DEVTOOLS_AXI_AUTO_CONNECT=1 CHROME_DEVTOOLS_AXI_SESSION=<PROJECT_TOKEN> "
                "CHROME_DEVTOOLS_AXI_BRIDGE_TIMEOUT_MS=120000 npx -y chrome-devtools-axi pages\n```\n")
        self.assertEqual(self._flagged(call, self._before()), [CHROME_UI_RELAY_BRIDGE_WAIT_NAME])
        self.assertEqual(self._flagged(call, NOT_REGISTRY_KEYS), [])

    def test_the_skill_names_the_bridge_wait_its_only_name_beyond_the_prior_allowlist(self):
        text = (REPO_ROOT / self.PATH).read_text(encoding="utf-8")
        self.assertEqual(self._flagged(text, self._before()), [CHROME_UI_RELAY_BRIDGE_WAIT_NAME],
                         "CR-MDB-076 §S2: the skill sets the bridge wait on every call")


class ProjectValueDetectorTest(unittest.TestCase):
    """§S3 gate 2's detector — proved on synthetic texts, so the gate can fail."""

    def _find(self, text: str) -> list[str]:
        return _project_value_findings("fixture.md", text, SCHEMA_KEYS)

    def test_a_schema_key_assigned_a_literal_value_is_found(self):
        text = ('PROJECT_NAME=Acme\n'
                '`SANDESH_PROJECT="Acme Corp"`\n'
                "export PROJECT_ACRONYM='ACM'\n")
        self.assertEqual(self._find(text), [
            at_line("fixture.md", 1) + ": PROJECT_NAME assigned 'Acme'",
            at_line("fixture.md", 2) + ": SANDESH_PROJECT assigned '\"Acme Corp\"'",
            at_line("fixture.md", 3) + ": PROJECT_ACRONYM assigned \"'ACM'\"",
        ])

    def test_placeholders_and_non_schema_keys_are_not_values(self):
        clean = ("PROJECT_ACRONYM=<acronym>\n"
                 "`PROJECT_NAME=<Project>`\n"
                 'CRUCIBLE_PROJECT_KEY=\n'
                 'REPO_OWNER=""\n'
                 "SANDESH_PROJECT=$PROJECT_NAME\n"
                 "CRUCIBLE_MAVEN_DIR=backend\n"
                 "MY_PROJECT_NAME=Acme\n")
        self.assertEqual(self._find(clean), [])

    def test_a_uuid_shaped_project_key_is_found(self):
        text = "key `019c9ff7-222f-7ae5-9121-2ae549e4d97A` here; not 019c9ff7-222f\n"
        self.assertEqual(self._find(text),
                         [at_line("fixture.md", 1) + ": UUID 019c9ff7-222f-7ae5-9121-2ae549e4d97A"])

    def test_a_real_projects_sandesh_address_or_project_flag_is_found(self):
        text = ("Send to Mainline - ModelB.\n"
                "sandesh send --project Roundhouse --to x\n"
                "Track 2 - Nai reports.\n"
                "--project=Crucible\n")
        self.assertEqual(self._find(text), [
            at_line("fixture.md", 1) + ": Sandesh id 'Mainline - ModelB'",
            at_line("fixture.md", 2) + ": Sandesh id '--project Roundhouse'",
            at_line("fixture.md", 3) + ": Sandesh id 'Track 2 - Nai'",
            at_line("fixture.md", 4) + ": Sandesh id '--project=Crucible'",
        ])

    def test_placeholder_sandesh_addresses_are_not_values(self):
        clean = ("Send to `Mainline - <Project>` or `Track N - <Project>`.\n"
                 "sandesh inbox --project <Project>\n"
                 "sandesh inbox --project \"$SANDESH_PROJECT\"\n"
                 "Crucible's client and the Sandesh CLI are tools, not ids.\n")
        self.assertEqual(self._find(clean), [])

    def test_a_real_projects_name_token_or_acronym_in_prose_is_found(self):
        findings = self._find("Crucible: token `crucible` · acronym `CRU`.\n"
                              "Sandesh project `ModelB` routes it.\n"
                              "The MDB-owned bundles ship.\n")
        for expected in (at_line("fixture.md", 1) + ": project identity 'token `crucible'",
                         at_line("fixture.md", 1) + ": acronym 'CRU'",
                         at_line("fixture.md", 2) + ": project identity 'project `ModelB'",
                         at_line("fixture.md", 3) + ": acronym 'MDB'"):
            self.assertIn(expected, findings)

    def test_a_real_orchestrator_label_is_found(self):
        self.assertEqual(self._find("The orchestrator `vidushi-mdb` runs it.\n"),
                         [at_line("fixture.md", 1) + ": orchestrator label 'vidushi-mdb'"])
        self.assertIn(at_line("fixture.md", 1) + ": orchestrator label 'Mainline-roundhouse'",
                      self._find("Label Mainline-roundhouse.\n"))

    def test_a_yaml_style_assignment_is_found(self):
        self.assertIn(at_line("fixture.md", 1) + ": PROJECT_ACRONYM assigned 'MDB'",
                      self._find("PROJECT_ACRONYM: MDB\n"))
        self.assertIn(at_line("fixture.md", 1) + ": REPO_OWNER assigned 'acme'",
                      self._find("  REPO_OWNER: acme\n"))

    def test_a_new_real_projects_sandesh_address_is_found(self):
        self.assertEqual(self._find("Track 3 - Switchyard reports.\n"),
                         [at_line("fixture.md", 1) + ": Sandesh id 'Track 3 - Switchyard'"])

    def test_a_real_remote_owner_is_found(self):
        findings = self._find("gh auth switch --user antojk\n"
                              "host alias `github.com-antojk`\n")
        self.assertEqual(findings, [at_line("fixture.md", 1) + ": remote owner 'antojk'",
                                    at_line("fixture.md", 2) + ": remote owner 'antojk'"])

    def test_cr_ids_placeholders_and_tool_names_are_not_values(self):
        clean = ("Cited as CR-MDB-043 §S3 and `CR-RND-001`; a `CR-RND` item.\n"
                 "Agent CR-MDB-043-C4-FIX, CR-SAN-013-C1-RED.\n"
                 "Solo `vidushi-<token>`, multi `Mainline-<token>`.\n"
                 "PROJECT_ACRONYM: <acronym>\n"
                 "`PROJECT_NAME`: the project's display name\n"
                 "Load the crucible skill; Crucible's client and the Sandesh CLI.\n"
                 "Run `~/.crucible/clients/python-crucible.py`; skill name `crucible-register`.\n"
                 "The project in Crucible; 2 MB of RAM.\n"
                 "name: crucible\n"
                 "Each project Sandesh note names its id.\n")
        self.assertEqual(self._find(clean), [])

    def test_a_schema_entry_with_a_value_like_or_non_s1_field_is_found(self):
        entries = [
            {"name": "TEAM_LEAD", "description": "d", "default": "alice"},
            {"name": "BUDGET", "value": "42", "colour": "red"},
            {"name": "CLEAN", "description": "d", "validate": "non_empty"},
        ]
        self.assertEqual(_schema_value_fields(entries),
                         ["TEAM_LEAD.default", "BUDGET.colour", "BUDGET.value"])


class NoProjectValueShipsGateTest(unittest.TestCase):
    """§S3 gate 2: no shipped skill (Crucible's imported bundles exempt),
    template, hook or the schema carries a literal project value."""

    def test_the_real_project_set_is_derived_from_the_repos_own_records(self):
        """Every real name, acronym and owner the detector knows is recorded in
        this repo's own records (never read from `$HOME`); each token is the
        lower-cased recorded name."""
        records = [REPO_ROOT / "AGENTS.md"] + [
            path for root in ("docs", "audits", "archive")
            for path in sorted((REPO_ROOT / root).rglob("*.md"))]
        text = "\n".join(p.read_text(encoding="utf-8") for p in records if p.is_file())
        for name in REAL_SANDESH_PROJECTS + REAL_REPO_OWNERS:
            with self.subTest(value=name):
                self.assertRegex(text, r"(?<![A-Za-z0-9])" + re.escape(name) + r"(?![A-Za-z0-9])")
        for acronym in REAL_PROJECT_ACRONYMS:
            with self.subTest(acronym=acronym):
                self.assertIn(f"CR-{acronym}-", text)
        self.assertEqual(REAL_PROJECT_TOKENS,
                         tuple(n.lower() for n in REAL_SANDESH_PROJECTS))

    def test_the_provenance_exemption_is_exactly_the_handover_record(self):
        self.assertEqual(PROVENANCE_RECORDS, {"skills-src/CRUCIBLE-HANDOVER.md"})
        self.assertTrue(HANDOVER_MD.is_file())
        self.assertFalse((HANDOVER_MD.parent / "SKILL.md").exists(),
                         "the exempt record must sit outside any bundle")

    def test_no_shipped_text_carries_a_project_value(self):
        files = _shipped_files(exempt=PROVENANCE_RECORDS)
        files.append((SCHEMA_WHEEL_MEMBER, SCHEMA_PATH.read_text(encoding="utf-8")))
        findings = [f for path, text in files
                    for f in _project_value_findings(path, text, SCHEMA_KEYS)]
        self.assertEqual(findings, [], "§S3: shipped text carries a project value")

    def test_the_schema_has_no_value_like_field(self):
        self.assertEqual(_schema_value_fields(_schema_table()[1]), [],
                         "§S3: the schema carries rules only, never a value")


# ------------------------------------ the Crucible key is never in .env.local ----

#: A reference to the Crucible project key: a schema key name, or the phrase.
_KEY_REFERENCE_RE = re.compile(
    r"\b(?:" + "|".join(sorted(SCHEMA_KEYS)) + r")\b|project[ _-]?key|projectkey",
    re.IGNORECASE)
_ENV_LOCAL_RE = re.compile(r"\.env\.local\b")
#: A sentence that names `.env.local` only to say the key is NOT there.
_NEGATION_RE = re.compile(
    r"\b(?:never|not|no longer|moved out of|instead of|rather than)\b", re.IGNORECASE)
_SENTENCE_END_RE = re.compile(r"(?<=[.;!?])\s+")


def _key_in_env_local_findings(path: str, text: str) -> list[str]:
    """``path:line`` for every sentence that places a registry key (or "the
    project key") in ``.env.local``: one sentence naming both, with no
    negation. Sentences are read per paragraph, so a wrapped line still
    counts; the line reported is the sentence's first."""
    out = []
    bounds = [0, *(m.end() for m in re.finditer(r"\n[ \t]*\n", text)), len(text)]
    for p_start, p_end in zip(bounds, bounds[1:], strict=False):
        paragraph = text[p_start:p_end]
        start = 0
        for match in [*_SENTENCE_END_RE.finditer(paragraph), None]:
            end = match.start() if match else len(paragraph)
            sentence = paragraph[start:end]
            if (_ENV_LOCAL_RE.search(sentence) and _KEY_REFERENCE_RE.search(sentence)
                    and not _NEGATION_RE.search(sentence)):
                line = text.count("\n", 0, p_start + start) + 1
                out.append(f"{path}:{line}")
            start = match.end() if match else end
    return out


class KeyInEnvLocalDetectorTest(unittest.TestCase):
    """The detector for shipped text placing the Crucible key in `.env.local`,
    proved on synthetic texts in both directions."""

    def test_a_sentence_placing_the_key_in_env_local_is_found(self):
        text = ("Intro line.\n\n"
                "Tool config like `CRUCIBLE_PROJECT_KEY` (which lives in the gitignored\n"
                "`.env.local` overlay). Next sentence.\n\n"
                "Paste the project key into `.env.local` after registering.\n")
        self.assertEqual(_key_in_env_local_findings("f.md", text),
                         [at_line("f.md", 3), at_line("f.md", 6)])

    def test_negated_or_unrelated_env_local_mentions_are_not_found(self):
        clean = ("`CRUCIBLE_PROJECT_KEY` lives in `.env`, never `.env.local`.\n"
                 "The key moved out of `.env.local` into `.env`.\n"
                 "`.env.local` is the gitignored overlay for local-only values.\n"
                 "Put `CRUCIBLE_PROJECT_KEY` in `.env`. `.env.local` is gitignored.\n")
        self.assertEqual(_key_in_env_local_findings("f.md", clean), [])


class NoShippedTextPutsTheKeyInEnvLocalTest(unittest.TestCase):
    """§S1/§S2 defect: Model B-owned shipped text (Crucible's imported bundles
    and the provenance record exempt) never says the Crucible project key
    lives in, or is filled in, `.env.local` — it lives in `.env`."""

    def test_no_shipped_text_places_the_key_in_env_local(self):
        files = _shipped_files(exempt=PROVENANCE_RECORDS)
        self.assertTrue(any(p == "skills-src/model-b/SKILL.md" for p, _ in files))
        findings = [f for path, text in files for f in _key_in_env_local_findings(path, text)]
        self.assertEqual(
            findings, [],
            "§S2: CRUCIBLE_PROJECT_KEY is in `.env` (Crucible's client reads only "
            "`<project-dir>/.env`); shipped text still places it in `.env.local`",
        )


class CrucibleIdentityPointerDetectorTest(unittest.TestCase):
    """CR-MDB-046 \u00a7S2: :data:`CRUCIBLE_IDENTITY_POINTER_RE`, proven both ways on synthetic
    naming lines."""

    TODAY = (f"{GOLDEN_NAMING_LINE_PREFIX} Crucible agentIds follow the stack client's "
             "agent-naming header \u2014 never improvised.")

    def test_a_pointer_to_the_crucible_skills_identity_section_matches_in_either_order(self):
        for line in (self.TODAY[:-1] + "; see the `crucible` skill's \u00a7 \"Identity\".",
                     self.TODAY[:-1] + " (the Identity section of the `crucible` skill)."):
            with self.subTest(line=line):
                self.assertRegex(line, CRUCIBLE_IDENTITY_POINTER_RE)
                self.assertTrue(line.startswith(GOLDEN_NAMING_LINE_PREFIX))

    def test_todays_line_and_a_pointer_elsewhere_do_not_match(self):
        for line in (self.TODAY,
                     self.TODAY[:-1] + "; see the `crucible` skill.",
                     self.TODAY[:-1] + "; see the `model-b` skill's Identity section."):
            with self.subTest(line=line):
                self.assertNotRegex(line, CRUCIBLE_IDENTITY_POINTER_RE)


class StackLineDetectorTest(unittest.TestCase):
    """CR-MDB-046 §S4: :func:`stack_line_findings`, proven both ways on synthetic stack lines.

    MIGRATED (CR-MDB-085 cycle 277 RED, §S1.5/AC3): ``TODAY`` is the pre-CR-MDB-046 line, written
    out (it named the ``python`` stack skills and called the agents frozen); ``CR046`` is the line
    ``_render_agents_md`` renders before CR-MDB-085, which fails on its stack-skill clause alone.
    MIGRATED at CR-MDB-119 (§S2/AC6): ``GOOD`` names python's one declared stack skill,
    ``scope-probing``, beside its report bundle (was: no stack skill)."""

    TODAY = (f"- {STACKS}: use the `{STACKS}` stack skills and generated RED/GREEN/VERIFY/FIX "
             "agents as frozen at scaffold time.")
    CR046 = (f"- {STACKS}: use the `{STACKS}` stack skills and generated RED/GREEN/VERIFY/FIX "
             "agents, rendered at scaffold time; re-render them with `modelb-axi agents`.")
    GOOD = (f"{GOLDEN_STACK_LINE_PREFIX} use the `scope-probing` stack skill and "
            "`crucible-report-python` skill and generated RED/GREEN/VERIFY/FIX agents, "
            "rendered at scaffold time; re-render them with `modelb-axi agents`.")

    def test_the_new_line_passes_and_todays_fails_on_all_four(self):
        self.assertEqual(stack_line_findings(self.GOOD), [])
        self.assertEqual(stack_line_findings(self.TODAY),
                         [STACK_SKILL_FINDING,
                          "still calls the agents frozen",
                          "does not say the agents are rendered at scaffold time",
                          "does not name re-rendering with `modelb-axi agents`"])

    def test_the_cr046_line_fails_only_on_its_stack_skill_clause(self):
        self.assertEqual(stack_line_findings(self.CR046), [STACK_SKILL_FINDING])

    def test_each_phrase_bites(self):
        for old, new in (("rendered at scaffold time", "frozen at scaffold time"),
                         ("rendered at scaffold time", "made at scaffold time"),
                         ("`modelb-axi agents`", "hand"),
                         # MIGRATED at CR-MDB-119 (§S2/AC6): the stack-skill clause bites when it
                         # names another skill, one too many, none, or no backticked name.
                         ("`scope-probing` stack skill", "`python` stack skill"),
                         ("`scope-probing` stack skill",
                          "`scope-probing`, `rust-stack` stack skills"),
                         ("`scope-probing` stack skill and ", ""),
                         ("`scope-probing` stack skill", "Python Stack Skills"),
                         ("`crucible-report-python` skill and ",
                          "`crucible-report-python` skill and the scope stack skill and "),
                         ("generated RED/GREEN/VERIFY/FIX agents", "agents")):
            with self.subTest(old=old, new=new):
                self.assertNotEqual(stack_line_findings(self.GOOD.replace(old, new)), [])

    def test_the_comparison_filter_drops_only_the_stack_line(self):
        text = f"## Skill freeze\n{self.TODAY}\n- other line\n"
        self.assertEqual(_without_stack_lines(text), "## Skill freeze\n- other line")


if __name__ == "__main__":
    unittest.main()
