"""Scaffold flow of the one ``modelb-axi`` binary (CR-MDB-013 §S2).

``modelb-axi init`` is the scaffold: it makes every rule this project
forged (registry, docs model, stack skills, git+git-flow,
registrations) correct-by-construction for a NEW project under
``--target``. Cycle C1 ships the entry + flag surface, the installed-
harness seam, validation, and the ``--dry-run`` plan; the real emission
(§S3/§S4 writes + the initial commit) is cycle C2 and fills
:func:`_emit_plan`.

Harness seam (DN-scaffold-packaging.md §3 / Q1): the installed harness
set is read from ``install.toml [install].harnesses`` under
``$MODELB_HOME`` — never re-asked per project. ``--harnesses`` is the
DEV-ONLY source when no ``install.toml`` exists; with neither, ``init``
refuses to guess and fails naming ``install.toml``.

Channels: stdout carries exactly one TOON AXI envelope
(``modelb_axi.axi``); ALL human progress goes to stderr.

Repo-local rule: ``--dry-run`` writes NOTHING under ``--target``, and a
failure init can detect in validation (CR-MDB-033 §S1) is raised before
the first write. A failure DURING emission may leave a partial tree:
emission is not staged through a temp dir, so the ``init`` failure
envelope carries ``emitted`` -- the same field the success envelope uses
-- listing exactly the files written before the failure (CR-MDB-033 §S4).
Each file is itself written atomically (§S2). Stdlib only.
"""

import argparse
import datetime
import difflib
import functools
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tomllib
import unicodedata
from pathlib import Path, PurePosixPath

from modelb_axi import (
    __version__,
    agents,
    hooks,
    lean_ctx_config,
    permission_policy,
    project_bundles,
    project_trust,
    requirements,
    stack_skills,
    toon,
    workflows,
)
from modelb_axi import declaration as test_declaration
from modelb_axi._fsutil import atomic_write
from modelb_axi.axi import envelope
from modelb_axi.capabilities import (
    ABSENT,
    DETECTED,
    load_crucible_clients,
    no_mistakes_runs_with_pi,
    probe_crucible_client,
    probe_global_policy,
    resolve_agent_dir,
)
from modelb_axi.config import INSTALL_TOML_NAME, _toml_string, load_install_toml
from modelb_axi.deploy import default_asset_root
from modelb_axi.harness import (
    HARNESS_ROSTER_IDS,
    UnknownHarnessError,
    parse_harnesses,
)
from modelb_axi.hooks import compile_wiring

# §S2 stack roster for --stacks validation.
KNOWN_STACKS: tuple[str, ...] = (
    "arduino", "bun", "python", "quarkus", "rust", "java",
)

# Plan inputs every init needs that are NOT registry keys (flag dest ->
# flag name); the registry's own required values come from the schema's
# ask+required keys (CR-MDB-043 §S2), inserted at the matching positions.
_PLAN_REQUIRED_FLAGS: tuple[tuple[str, str], ...] = (
    ("repo_shape", "--repo-shape"),
    ("target", "--target"),
)

#: The packaged project-settings schema (CR-MDB-043 §S1), read by
#: :func:`run_init` and :func:`run_agents` at call time.
PROJECT_SCHEMA_PATH = Path(__file__).resolve().parent / "project_schema.toml"

#: Every declared requirement id — what a schema ``when`` may name, and
#: the keys of ``init``'s ``tools`` field (CR-MDB-045 §S2/§S3).
_REQUIREMENT_IDS: tuple[str, ...] = tuple(r["id"] for r in requirements.REQUIREMENTS)

#: ``init``'s tool states (CR-MDB-045 §S2), best to worst.
TOOL_PRESENT, TOOL_UNKNOWN, TOOL_ABSENT = "present", "unknown", "absent"
_PRESENT_VERDICTS = frozenset({"detected", "installed"})
#: Verdicts read as absent: ``outdated`` is a ``sandesh`` below its version
#: floor, reported like ``absent`` (CR-MDB-047 §S1).
_ABSENT_VERDICTS = frozenset({"absent", "outdated"})
_TOOL_RANK = {TOOL_PRESENT: 0, TOOL_UNKNOWN: 1, TOOL_ABSENT: 2}

#: A requirement id -> the key an older ``install.toml`` recorded its
#: verdict under: ``worktree`` was the ``watcher`` row before CR-MDB-047
#: §S1.
_LEGACY_KEYS: dict[str, str] = {"worktree": "watcher"}


def _tool_state(verdict) -> str:
    """One recorded verdict as a tool state: ``detected``/``installed`` are
    present, ``absent``/``outdated`` are absent, anything else (none) is
    unknown."""
    if verdict in _PRESENT_VERDICTS:
        return TOOL_PRESENT
    return TOOL_ABSENT if verdict in _ABSENT_VERDICTS else TOOL_UNKNOWN


def _recorded(capabilities: dict, deps: dict, key: str):
    """The verdict recorded for ``key``: ``[capabilities]``, else ``[deps]``,
    else its pre-rename key in ``[capabilities]`` (:data:`_LEGACY_KEYS`)."""
    verdict = capabilities.get(key, deps.get(key))
    if verdict is None and key in _LEGACY_KEYS:
        verdict = capabilities.get(_LEGACY_KEYS[key])
    return verdict


def read_tool_verdicts(install: dict, stacks: list[str]) -> tuple[dict, list[str]]:
    """The installation's recorded verdicts as ``init``'s ``tools`` map
    (CR-MDB-045 \u00a7S2) \u2014 read from a parsed ``install.toml``, never probed.

    An always-scoped row takes its ``[capabilities]`` verdict, else its
    ``[deps]`` one (uv, sandesh, crucible). A stack-scoped row takes the
    worst state over the project's stacks and each stack's probes:
    ``<stack>.client`` for ``crucible-client``, ``<stack>.<probe>`` for
    ``toolchain``. A ``no-mistakes-pi``-scoped row (CR-MDB-095 §S1.6) is
    listed only when ``install.toml`` records a verdict for it, and is never
    unrecorded. Returns ``(tools, unrecorded)``: ``unrecorded`` names
    each row with a verdict missing from ``install.toml``."""
    capabilities = install.get("capabilities")
    capabilities = capabilities if isinstance(capabilities, dict) else {}
    deps = install.get("deps")
    deps = deps if isinstance(deps, dict) else {}
    tools: dict = {}
    unrecorded: list[str] = []
    for row in requirements.REQUIREMENTS:
        rid = row["id"]
        if row["scope"] == requirements.NO_MISTAKES_PI_SCOPE:
            verdict = _recorded(capabilities, deps, rid)
            if verdict is not None:
                tools[rid] = _tool_state(verdict)
            continue
        if row["scope"] == "always":
            keys = [rid]
        else:
            project = [s for s in stacks if s in row["scope"]]
            if rid == "toolchain":
                keys = [f"{s}.{p['name']}" for s in project
                        for p in requirements.STACK_TOOLCHAINS.get(s, ())]
            else:
                keys = [f"{s}.client" for s in project]
        verdicts = [_recorded(capabilities, deps, k) for k in keys]
        if not keys or any(v is None for v in verdicts):
            unrecorded.append(rid)
        states = [_tool_state(v) for v in verdicts] or [TOOL_UNKNOWN]
        tools[rid] = max(states, key=_TOOL_RANK.__getitem__)
    return tools, unrecorded


def _tool_key_states(install: dict, stacks: list[str]) -> dict:
    """The state of every recorded key behind the project's tools map
    (CR-MDB-045 §S5): each always-scoped row by id, and for each of the
    project's stacks ``<stack>.client`` and ``<stack>.<probe>`` — the
    per-stack detail the capability contract lists; a ``no-mistakes-pi``-scoped
    row only when its verdict is recorded (CR-MDB-095 §S1.6). Read the way
    :func:`read_tool_verdicts` reads them; never probed."""
    capabilities = install.get("capabilities")
    capabilities = capabilities if isinstance(capabilities, dict) else {}
    deps = install.get("deps")
    deps = deps if isinstance(deps, dict) else {}
    keys = [r["id"] for r in requirements.REQUIREMENTS if r["scope"] == "always"
            or (r["scope"] == requirements.NO_MISTAKES_PI_SCOPE
                and _recorded(capabilities, deps, r["id"]) is not None)]
    for stack in stacks:
        keys.append(f"{stack}.client")
        keys += [f"{stack}.{p['name']}" for p in requirements.STACK_TOOLCHAINS.get(stack, ())]
    return {key: _tool_state(_recorded(capabilities, deps, key)) for key in keys}


def _active_schema(schema: list[dict], tools: dict) -> list[dict]:
    """The schema keys this project renders: a ``when`` key only when its
    tool is present (CR-MDB-045 \u00a7S3)."""
    return [e for e in schema if "when" not in e or tools.get(e["when"]) == TOOL_PRESENT]

def _overrides_not_applied(schema: list[dict], tools: dict, inputs: dict) -> list[str]:
    """A note for each flag given for a ``when`` key its tool leaves out \u2014
    e.g. a fixture key's flag while its tool is not present (CR-MDB-045
    \u00a7S4). No packaged key carries ``when`` since CR-MDB-088 §S1.4, so
    ``--knowledge-category`` is always applied and never noted."""
    notes = []
    for entry in schema:
        if "when" not in entry or tools.get(entry["when"]) == TOOL_PRESENT:
            continue
        flag = entry.get("override") or entry.get("flag")
        if flag and inputs.get(_flag_dest(flag)) is not None:
            state = tools.get(entry["when"], TOOL_UNKNOWN)
            notes.append(f"{flag} given, but {entry['when']} is {state} \u2014 "
                         f"{entry['name']} is not applied")
    return notes


class ScaffoldError(ValueError):
    """A validation failure that aborts ``init`` before any write."""


# CR-MDB-025 §S6 — the `.env` key recording the project's stacks (the `.env` is
# gitignored and machine-local, CR-MDB-094 §S1.1).
PROJECT_STACKS_KEY = "PROJECT_STACKS"

#: CR-MDB-047 §S2: the ``.envrc`` ``init`` writes beside every ``.env`` —
#: direnv's ``dotenv`` loads that ``.env`` into the environment.
ENVRC_TEXT = "dotenv\n"

#: CR-MDB-057 §S2: the one ``crucible.toml`` ``init`` writes, at the root
#: beside the root ``.env``. It declares the gate steps the project never runs
#: and no ``[client]`` table: a client reads ``[client] url`` from the
#: project's ``crucible.toml``, then the install's, so the project uses the
#: install's board; with neither declaring one, the client refuses (CR-MDB-117
#: §S2 — there is no default board).
CRUCIBLE_TOML_NAME = "crucible.toml"
#: The no-mistakes steps ``[gate] skip`` names in :data:`CRUCIBLE_TOML_TEXT`; added to an
#: existing ``crucible.toml`` only when its ``[gate]`` has no ``skip`` (CR-MDB-099 §S4.1).
CRUCIBLE_GATE_SKIP = ("push", "pr", "ci")
CRUCIBLE_TOML_TEXT = (
    "# Crucible client configuration for this project (read from the project root).\n"
    "#\n"
    "# [gate] skip: the no-mistakes steps `gate-run` never runs here. `push` would\n"
    "# push the branch the gate runs on (a release branch's push fires the release\n"
    "# rehearsal). `pr` would open a pull request, which a git-flow project that\n"
    "# merges directly never has. `ci` watches that pull request's checks, so the\n"
    "# gate would otherwise block until `ci_timeout`. An explicit `gate-run --skip`\n"
    "# replaces this list; `--skip \"\"` skips nothing.\n"
    "#\n"
    "# A client reads [client] url from the project's crucible.toml, then the\n"
    "# install's (beside its clients/). This file has no [client] table, so the\n"
    "# install's board is used. A client refuses to run when neither file\n"
    "# declares one.\n"
    "[gate]\n"
    "skip = [\"push\", \"pr\", \"ci\"]\n"
)

#: CR-MDB-058 §S5: the one ``CHANGELOG.md`` ``init`` writes, at the root only,
#: in §S1's starting form — a ``# Changelog`` title, the Keep a Changelog and
#: Semantic Versioning links, and an empty ``## [Unreleased]``. A root
#: ``CHANGELOG.md`` already present is the project's own: never overwritten.
CHANGELOG_NAME = "CHANGELOG.md"
CHANGELOG_TEXT = (
    "# Changelog\n"
    "\n"
    "All notable changes to this project are documented in this file. The format is based on\n"
    "[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to\n"
    "[Semantic Versioning](https://semver.org/spec/v2.0.0.html).\n"
    "\n"
    "## [Unreleased]\n"
)


def resolve_harnesses(home: Path, dev_override: str | None,
                      verb: str = "init") -> tuple[list[str], str]:
    """Resolve the installed harness set per the §S2 seam.

    ``verb`` names the verb in the refusal of an unrecorded set: ``init``'s
    message (which ``agents`` shares) offers the ``--harnesses`` dev override;
    any other verb has no such override, and its message names only the
    installer (CR-MDB-082 §S1.3).

    Returns ``(harness_ids, source)`` where source names where the set
    came from. Raises :class:`ScaffoldError` when neither
    ``install.toml`` nor the ``--harnesses`` dev override supplies it,
    and :class:`UnknownHarnessError` for an id outside the roster from
    EITHER source (CR-MDB-033 §S5) — a stale ``install.toml`` id is
    rejected exactly like the dev override, in validation, before any
    write.
    """
    installed = load_install_toml(home).get("install", {}).get("harnesses")
    if installed:
        reject_recorded_harnesses(home)
        return [str(h) for h in installed], "install.toml"
    requested = parse_harnesses(dev_override)
    if requested:
        _reject_unknown_harnesses(requested)
        return requested, "--harnesses (dev override)"
    if verb != "init":
        raise ScaffoldError(
            f"no install.toml under {home} records the installed harness set; {verb} "
            "never guesses it — run the installer, which writes install.toml"
        )
    raise ScaffoldError(
        f"no install.toml under {home} and no --harnesses given; init "
        "never guesses the installed harness set — run the installer "
        "(which writes install.toml) or pass the --harnesses dev override"
    )


def _reject_unknown_harnesses(harness_ids: list[str]) -> None:
    """Raise :class:`UnknownHarnessError` naming any id outside the roster."""
    unknown = [h for h in harness_ids if h not in HARNESS_ROSTER_IDS]
    if unknown:
        raise UnknownHarnessError(unknown)


def harness_recovery_command(home: Path) -> str:
    """The re-run that replaces a stale recorded harness set
    (CR-MDB-031 §S1): ``modelb-axi --reinstall`` against ``home`` with the
    recorded target root and stacks (``<dir>`` when none is recorded),
    ``--harnesses`` set to the roster, and ``--allow-missing-capabilities``
    when the install recorded it (the re-run would otherwise fail the
    pre-flight the recorded install passed). Values are shell-quoted."""
    install = load_install_toml(home).get("install", {})
    target_root = install.get("target_root")
    stacks = install.get("stacks")
    parts = ["modelb-axi", "--reinstall", "--modelb-home", shlex.quote(str(home)),
             "--target-root",
             shlex.quote(target_root) if isinstance(target_root, str) and target_root
             else "<dir>"]
    if isinstance(stacks, list) and stacks and all(isinstance(s, str) for s in stacks):
        parts += ["--stacks", shlex.quote(",".join(stacks))]
    parts += ["--harnesses", ",".join(HARNESS_ROSTER_IDS)]
    allow_missing = install.get("allow_missing_capabilities")
    if isinstance(allow_missing, bool) and allow_missing:
        parts.append("--allow-missing-capabilities")
    return " ".join(parts)


def reject_recorded_harnesses(home: Path) -> None:
    """Refuse an ``install.toml`` whose ``[install].harnesses`` records an
    id outside the roster (CR-MDB-033 §S5; CR-MDB-031 §S1 — e.g. a retired
    harness recorded by an older install). The raised
    :class:`UnknownHarnessError` names the id(s) and the recovery re-run;
    nothing is written. A no-op when no harness set is recorded."""
    installed = load_install_toml(home).get("install", {}).get("harnesses")
    if not installed:
        return
    unknown = [str(h) for h in installed if str(h) not in HARNESS_ROSTER_IDS]
    if unknown:
        raise UnknownHarnessError(
            unknown,
            recovery=(f"{home / INSTALL_TOML_NAME} records it; recover with "
                      f"`{harness_recovery_command(home)}`"),
        )


def parse_stacks(raw: str) -> list[str]:
    """A ``--stacks`` CSV against :data:`KNOWN_STACKS` — shared by
    ``init``, ``agents`` and the installer (CR-MDB-036 §S7). An
    unsupported name raises :class:`ScaffoldError` listing the supported
    stacks."""
    # Duplicates collapse to the first occurrence, order kept (cycle-91
    # finding 10): a stack is recorded, probed and deployed once.
    stacks = list(dict.fromkeys(s.strip() for s in raw.split(",") if s.strip()))
    unknown = [s for s in stacks if s not in KNOWN_STACKS]
    if unknown:
        raise ScaffoldError(
            f"unknown stack id(s): {', '.join(unknown)}; "
            f"valid stacks: {', '.join(KNOWN_STACKS)}"
        )
    if not stacks:
        raise ScaffoldError("--stacks must name at least one stack")
    return stacks


def _sub_projects(repo_shape: str) -> list[str]:
    """Sub-project dirs for the shape (empty for standalone)."""
    if repo_shape == "standalone":
        return []
    if repo_shape.startswith("monorepo:"):
        subs = [s.strip() for s in repo_shape.removeprefix("monorepo:").split(",") if s.strip()]
        if subs:
            return subs
    raise ScaffoldError(
        f"--repo-shape must be standalone or monorepo:<sub1,sub2,…>; got {repo_shape!r}"
    )


def plan_files(sub_projects: list[str]) -> list[str]:
    """Relative paths ``init`` will create under ``--target`` (§S3 set +
    ``.env.local``; the gitignored renders, CR-MDB-094 §S1.1, are not
    committed); the C2 emission walks this plan."""
    base = [
        ".env",
        ".envrc",
        ".env.local",
        ".gitignore",
        CRUCIBLE_TOML_NAME,
        CHANGELOG_NAME,
        "AGENTS.md",
        "docs/changes/.gitkeep",
        "docs/research/.gitkeep",
        "hooks/README.md",
        # CR-MDB-068 §S5: the release workflow and its two scripts, at the root only.
        *RELEASE_FILES,
        # CR-MDB-091 §S2: the project's lean-ctx config, at the root only.
        lean_ctx_config.CONFIG_RELPATH,
    ]
    for sub in sub_projects:
        base += [f"{sub}/.env", f"{sub}/.envrc", f"{sub}/AGENTS.md"]
    return base


#: The release workflow and its two scripts, as :func:`workflows.render` keys them
#: (CR-MDB-068 §S5).
RELEASE_FILES: tuple[str, ...] = (
    workflows.RELEASE_YML, workflows.STAMP_SCRIPT, workflows.SECTION_SCRIPT,
)
#: The registry key naming where a release publishes (CR-MDB-068 §S1).
RELEASE_TARGETS_KEY = "RELEASE_TARGETS"

#: The registry key holding the project's board key, empty until the project is
#: registered (CR-MDB-043 §S2; CR-MDB-106 §S2).
PROJECT_KEY_KEY = "CRUCIBLE_PROJECT_KEY"


#: The registry key naming the session's orchestrator, which every
#: orchestrator uses in every client and Sandesh call (CR-MDB-118 §S1).
ORCHESTRATOR_KEY = "WORKFLOW_ORCHESTRATOR"

#: The registry key holding the orchestration mode, ``solo`` or
#: ``multi:<N>``, asked by ``--mode`` (CR-MDB-100 §S4).
ORCHESTRATION_MODE_KEY = "ORCHESTRATION_MODE"


def _workflow_orchestrator(mode: str, token: str) -> str:
    """Derive rule: the mode-aware ``WORKFLOW_ORCHESTRATOR`` value (§S3.1;
    CR-MDB-118 §S1.1): ``vidushi-<token>`` solo, ``Mainline-<token>`` multi."""
    return f"vidushi-{token}" if mode == "solo" else f"Mainline-{token}"


def _track_launch(token: str, sandesh_project: str) -> str:
    """The Track launch command (CR-MDB-118 §S1.2): it sets the Track's
    orchestrator, ``track<N>-<token>``, beside its Sandesh address."""
    return (f"`env {ORCHESTRATOR_KEY}=track<N>-{token} "
            f'SANDESH_ADDRESS="Track <N> - {sandesh_project}" pi`')


# --- CR-MDB-043 §S1/§S2: the project-settings schema -----------------------

def _remove_whitespace(value: str) -> str:
    """Derive rule: ``value`` with every whitespace character removed."""
    return "".join(value.split())


_NON_KEBAB_RUN_RE = re.compile(r"[^a-z0-9]+")

def _knowledge_category(token: str) -> str:
    """Derive rule: the lean-ctx knowledge category of a project,
    ``<PROJECT_TOKEN>-workflow`` normalised to kebab-case (CR-MDB-045 §S4):
    lower-cased, every run of other characters (``_``, spaces, ``.``) one
    ``-``, none leading or trailing — so any accepted token derives a valid
    category and never makes ``init`` fail."""
    word = _NON_KEBAB_RUN_RE.sub("-", token.lower()).strip("-")
    return f"{word}-workflow" if word else "workflow"


_NON_SANDESH_ID_CHAR_RE = re.compile(r"[^A-Za-z0-9_]")


def _sandesh_id_default(name: str) -> str:
    """Derive rule: the default Sandesh project id, ``name`` with every character
    outside ``[A-Za-z0-9_]`` removed (CR-MDB-123 §S1). An empty result, or one
    starting with a digit, is refused by :func:`_check_sandesh_id`."""
    return _NON_SANDESH_ID_CHAR_RE.sub("", name)


def _sandesh_address(sandesh_project: str) -> str:
    """Derive rule: the project's Mainline Sandesh address,
    ``Mainline - <SANDESH_PROJECT>`` (CR-MDB-047 §S2)."""
    return f"Mainline - {sandesh_project}"


def _modelb_version(version: str) -> str:
    """Derive rule: the Model B version that renders the project, the init input
    ``modelb_version`` (CR-MDB-082 §S5.1)."""
    return version


def _production_branch_rule(target: str | None) -> str:
    """Derive rule: the production branch of the init input ``target``, ``init``'s
    ``--target`` (CR-MDB-123 §S3.1), decided by :func:`production_branch`; ``master`` with no
    target."""
    if not target:
        return workflows.DEFAULT_PRODUCTION_BRANCH
    return production_branch(Path(target).expanduser())


def production_branch(root: Path) -> str:
    """The production branch of the project at ``root`` (CR-MDB-123 §S3.1) — the one rule
    ``init`` and ``migrate`` share: git flow's ``gitflow.branch.master`` as written, else
    ``main`` when a ``main`` branch exists and ``master`` does not (the rule the
    ``block-raw-git-flow`` hook uses), else ``master``. A ``root`` holding no ``.git`` (a
    directory ``init`` creates) gets ``master``."""
    root = Path(root)
    if not (root / ".git").exists():
        return workflows.DEFAULT_PRODUCTION_BRANCH
    configured = (_git_output(root, "config", "--get", "gitflow.branch.master") or "").strip()
    if configured:
        return configured

    def has(branch: str) -> bool:
        return bool(_git_output(root, "rev-parse", "--verify", "--quiet",
                                f"refs/heads/{branch}"))

    if has("main") and not has("master"):
        return "main"
    return workflows.DEFAULT_PRODUCTION_BRANCH


#: Named derive rules a schema entry's ``rule`` refers to; each takes the
#: entry's ``inputs`` values positionally (CR-MDB-043 §S2).
DERIVE_RULES: dict = {
    "workflow_orchestrator": _workflow_orchestrator,
    "remove_whitespace": _remove_whitespace,
    "sandesh_id": _sandesh_id_default,
    "knowledge_category": _knowledge_category,
    "sandesh_address": _sandesh_address,
    "modelb_version": _modelb_version,
    "production_branch": _production_branch_rule,
}


def _check_non_empty(value: str) -> str:
    """Validate rule: a non-empty value."""
    if not value.strip():
        raise ValueError("must be non-empty")
    return value


def _check_no_whitespace(value: str) -> str:
    """Validate rule: a non-empty value containing no whitespace."""
    if not value or any(ch.isspace() for ch in value):
        raise ValueError("must be non-empty with no whitespace")
    return value


def _check_stack_csv(value: str) -> str:
    """Validate rule: a ``--stacks`` CSV of known stacks, normalised the
    way :func:`parse_stacks` records it."""
    return ",".join(parse_stacks(value))


_SANDESH_ID_PATTERN = "[A-Za-z][A-Za-z0-9_]*"
_SANDESH_ID_RE = re.compile(_SANDESH_ID_PATTERN)


def _check_sandesh_id(value: str) -> str:
    """Validate rule: a Sandesh project id by Sandesh's own rule,
    ``[A-Za-z][A-Za-z0-9_]*`` (CR-MDB-043 §S2 "Values"; CR-MDB-123 §S1)."""
    if not _SANDESH_ID_RE.fullmatch(value):
        raise ValueError(f"must match Sandesh's project-id rule {_SANDESH_ID_PATTERN} "
                         "(a letter, then letters, digits and `_`)")
    return value


_KEBAB_ID_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def _check_kebab_id(value: str) -> str:
    """Validate rule: a kebab-case id — lower-case letters and digits in
    ``-``-separated words (CR-MDB-045 §S4)."""
    if not _KEBAB_ID_RE.fullmatch(value):
        raise ValueError("must be a kebab-case id (lower-case letters and digits "
                         "in `-`-separated words)")
    return value


#: The release targets ``RELEASE_TARGETS`` may name, in canonical order
#: (CR-MDB-068 §S1): ``workflows`` owns the one definition.
RELEASE_TARGETS = workflows.RELEASE_TARGETS


def _check_release_targets_csv(value: str) -> str:
    """Validate rule: a ``RELEASE_TARGETS`` CSV of ``name`` or
    ``name:dir`` targets (CR-MDB-068 §S1), returned canonical: the order of
    :data:`RELEASE_TARGETS`, each ``dir`` normalised and a ``.`` dir
    omitted, no whitespace; empty for no target. Refuses a duplicate name, and
    every refusal of :func:`workflows.parse_target`, which parses each item."""
    found: dict[str, str] = {}
    for item in (part.strip() for part in value.split(",")) if value.strip() else ():
        name, directory = workflows.parse_target(item)
        if name in found:
            raise ValueError(f"names the release target {name} twice (a duplicate)")
        found[name] = directory
    return ",".join(name if found[name] == "." else f"{name}:{found[name]}"
                    for name in RELEASE_TARGETS if name in found)


def _check_orchestration_mode(value: str) -> str:
    """Validate rule: an ``ORCHESTRATION_MODE``, ``solo`` or ``multi:<N>``
    (CR-MDB-100 §S4.2) — the one check of ``--mode``. ``N``, the Track count, is ASCII
    digits and at least 1."""
    if value == "solo":
        return value
    count = value.removeprefix("multi:")
    if value.startswith("multi:") and count.isascii() and count.isdigit() and int(count) > 0:
        return value
    raise ValueError("must be solo or multi:<N>")


def _check_visibility(value: str) -> str:
    """Validate rule: a ``PROJECT_VISIBILITY``, ``public`` or ``private`` (CR-MDB-115 §S1),
    exactly as written."""
    if value in ("public", "private"):
        return value
    raise ValueError("must be public or private")


def _has_control_character(value: str) -> bool:
    """Whether ``value`` carries a control character (Unicode ``Cc``,
    newline and tab included)."""
    return any(unicodedata.category(ch) == "Cc" for ch in value)


#: Named validate rules a schema entry's ``validate`` refers to; each takes
#: the value and returns its canonical form, raising ``ValueError`` (or
#: :class:`ScaffoldError`) when it is invalid (CR-MDB-043 §S2).
VALIDATE_RULES: dict = {
    "non_empty": _check_non_empty,
    "no_whitespace": _check_no_whitespace,
    "stack_csv": _check_stack_csv,
    "sandesh_id": _check_sandesh_id,
    "kebab_id": _check_kebab_id,
    "release_targets_csv": _check_release_targets_csv,
    "orchestration_mode": _check_orchestration_mode,
    "visibility": _check_visibility,
    "production_branch": workflows.check_production_branch,
}

_SCHEMA_FILES = (".env", ".env.local")
_SCHEMA_SCOPES = ("root", "root+sub")
_SCHEMA_SOURCES = ("ask", "derive", "capture")

#: ``init`` inputs a derive rule may name besides the schema's own keys —
#: the argparse dests of ``init``'s plan flags (CR-MDB-043 §S2).
#: ``modelb_version`` is never a flag: it is always the installed
#: ``modelb_axi.__version__`` (CR-MDB-082 §S5.1).
#: ``target`` (``--target``) is the directory whose git state decides ``PRODUCTION_BRANCH``
#: (CR-MDB-123 §S3.1).
DERIVE_INIT_INPUTS = frozenset({"repo_shape", "modelb_version", "target"})


def _is_text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _check_entry_fields(entry: dict, where: str) -> None:
    """Refuse an entry lacking a field its source requires, or carrying one
    of the wrong type (CR-MDB-043 §S2 "Loading and validating")."""
    if not _is_text(entry.get("description")):
        raise ScaffoldError(f"{where}: description must be a non-empty string")
    readers = entry.get("readers")
    if not isinstance(readers, list) or not readers or not all(map(_is_text, readers)):
        raise ScaffoldError(f"{where}: readers must be a non-empty list of strings")
    if not isinstance(entry.get("required"), bool):
        raise ScaffoldError(f"{where}: required must be a boolean (true or false)")
    if entry["file"] == ".env.local" and entry["scope"] == "root+sub":
        raise ScaffoldError(
            f"{where}: file = \".env.local\" with scope = \"root+sub\" is refused "
            "— no sub-project .env.local is emitted")
    source = entry["source"]
    if source == "ask" and not str(entry.get("flag", "")).startswith("--"):
        raise ScaffoldError(f"{where}: an ask key names its --flag")
    if source == "derive":
        if entry.get("rule") not in DERIVE_RULES:
            raise ScaffoldError(
                f"{where}: unknown derive rule {entry.get('rule')!r}; "
                f"known: {', '.join(DERIVE_RULES)}")
        inputs = entry.get("inputs")
        if not isinstance(inputs, list) or not inputs or not all(map(_is_text, inputs)):
            raise ScaffoldError(f"{where}: a derive key names its inputs")
        if "override" in entry and not (
                isinstance(entry["override"], str) and entry["override"].startswith("--")):
            raise ScaffoldError(
                f"{where}: override must be a --flag; got {entry['override']!r}")
    if source == "capture" and not _is_text(entry.get("step")):
        raise ScaffoldError(f"{where}: a capture key names its step")


def _check_when(entry: dict, where: str) -> None:
    """Refuse a ``when`` that is not the id of a declared requirement row
    (CR-MDB-045 \u00a7S3)."""
    if "when" not in entry:
        return
    when = entry["when"]
    if not isinstance(when, str):
        raise ScaffoldError(f"{where}: when must be a requirement id string; got {when!r}")
    if when not in _REQUIREMENT_IDS:
        raise ScaffoldError(
            f"{where}: when {when!r} is not a declared requirement id; "
            f"known: {', '.join(_REQUIREMENT_IDS)}")


def load_schema(path: Path) -> list[dict]:
    """Load the project-settings schema at ``path`` (CR-MDB-043 §S1): its
    one top-level array of tables, one entry per key, in declaration
    order. Raises :class:`ScaffoldError` naming the key and the field for
    an unreadable schema, an illegal or missing field, a duplicate key, an
    unknown derive/validate rule name, or a derive input that is neither a
    declared key nor an ``init`` input — before ``init`` writes anything."""
    try:
        data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ScaffoldError(f"project schema {path}: {exc}") from exc
    tables = [v for v in data.values() if isinstance(v, list)]
    if len(tables) != 1 or not all(isinstance(e, dict) for e in tables[0]):
        raise ScaffoldError(
            f"project schema {path} must hold exactly one array of tables")
    entries = tables[0]
    seen: set[str] = set()
    for entry in entries:
        name = entry.get("name")
        if not isinstance(name, str) or not name:
            raise ScaffoldError(f"project schema {path}: an entry has no name")
        if name in seen:
            raise ScaffoldError(f"project schema {path}: {name} is declared twice")
        seen.add(name)
        where = f"project schema {path}: {name}"
        if entry.get("file") not in _SCHEMA_FILES:
            raise ScaffoldError(f"{where}: file must be one of {_SCHEMA_FILES}")
        if entry.get("scope") not in _SCHEMA_SCOPES:
            raise ScaffoldError(f"{where}: scope must be one of {_SCHEMA_SCOPES}")
        source = entry.get("source")
        if source not in _SCHEMA_SOURCES:
            raise ScaffoldError(f"{where}: source must be one of {_SCHEMA_SOURCES}")
        if entry.get("validate") not in VALIDATE_RULES:
            raise ScaffoldError(
                f"{where}: unknown validate rule {entry.get('validate')!r}; "
                f"known: {', '.join(VALIDATE_RULES)}")
        _check_entry_fields(entry, where)
        _check_when(entry, where)
    for entry in entries:
        for item in entry.get("inputs", []) if entry["source"] == "derive" else []:
            if item not in seen and item not in DERIVE_INIT_INPUTS:
                raise ScaffoldError(
                    f"project schema {path}: {entry['name']}: derive input {item!r} "
                    "(inputs) is neither a declared key nor an init input "
                    f"({', '.join(sorted(DERIVE_INIT_INPUTS))})")
    return entries


def _flag_dest(flag: str) -> str:
    """The argparse dest of ``flag`` (``--team-lead`` -> ``team_lead``)."""
    return flag.lstrip("-").replace("-", "_")


def _required_flags(schema: list[dict]) -> list[tuple[str, str]]:
    """``(dest, flag)`` of every value ``init`` requires: the schema's
    ask+required keys, then the non-registry plan inputs."""
    asked = [
        (_flag_dest(e["flag"]), e["flag"]) for e in schema
        if e["source"] == "ask" and e.get("required")
    ]
    return asked + list(_PLAN_REQUIRED_FLAGS)


def resolve_registry(schema: list[dict], inputs: dict) -> dict:
    """Every schema key's value for one ``init`` (CR-MDB-043 §S2), in
    schema order: an ask key from its flag's dest in ``inputs``, a derive
    key from its rule over its inputs (its ``override`` flag winning when
    given), a capture key empty (captured later). Each asked or derived
    value passes its validate rule; a failure raises :class:`ScaffoldError`
    naming the key and its flag. The init input ``modelb_version`` is
    always the installed version, whatever ``inputs`` holds (CR-MDB-082 §S5.1); with no init
    input ``target``, ``PRODUCTION_BRANCH`` derives ``master`` (CR-MDB-123 §S3.1)."""
    inputs = {"target": None, **inputs, "modelb_version": __version__}
    registry: dict = {}
    derived: set = set()
    for entry in schema:
        if entry["source"] == "ask":
            registry[entry["name"]] = inputs.get(_flag_dest(entry["flag"])) or ""
        elif entry["source"] == "capture":
            registry[entry["name"]] = ""
    for entry in schema:
        if entry["source"] != "derive":
            continue
        override = entry.get("override")
        value = inputs.get(_flag_dest(override)) if override else None
        if value is None:
            args = []
            for item in entry["inputs"]:
                if item in registry:
                    args.append(registry[item])
                elif item in inputs:
                    args.append(inputs[item])
                else:
                    raise ScaffoldError(
                        f"{entry['name']}: derive input {item!r} is not resolved")
            value = DERIVE_RULES[entry["rule"]](*args)
            derived.add(entry["name"])
        registry[entry["name"]] = value
    for entry in schema:
        name = entry["name"]
        if entry["source"] == "capture" or (not registry[name] and not entry.get("required")):
            continue
        flag = entry.get("flag") or entry.get("override")
        label = f"{name} ({flag})" if flag else name
        # CR-MDB-043 §S2 "Values": no rendered value carries a control
        # character (a newline would forge a second KEY=value line).
        if _has_control_character(registry[name]):
            raise ScaffoldError(
                f"{label}: value {registry[name]!r} contains a control character")
        hint = (f"; it is derived from "
                f"{', '.join(f'{i} ({registry.get(i, inputs.get(i))!r})' for i in entry['inputs'])}"
                f" — set it with {entry['override']}"
                if name in derived and entry.get("override") else "")
        try:
            registry[name] = VALIDATE_RULES[entry["validate"]](registry[name])
        except ScaffoldError as exc:
            raise ScaffoldError(f"{label}: {exc}{hint}") from exc
        except ValueError as exc:
            raise ScaffoldError(f"{label}: value {registry[name]!r} {exc}{hint}") from exc
    return registry


def _render_registry(schema: list[dict], registry: dict, file: str, *, sub: bool) -> str:
    """``KEY=value`` lines of every schema key living in ``file`` — only
    the ``root+sub`` keys for a sub-project (CR-MDB-043 §S2). Every value
    containing whitespace is double-quoted, whatever its source (asked,
    derived or captured), so direnv's dotenv parser accepts the line
    (CR-MDB-047 §S2); :func:`_read_env_value` reads it back unquoted."""
    return "".join(
        f"{e['name']}={_quoted_env_value(registry.get(e['name'], ''))}\n" for e in schema
        if e["file"] == file and (not sub or e["scope"] == "root+sub")
    )


def _quoted_env_value(text: str) -> str:
    """``text`` as a ``.env`` value: double-quoted when it contains whitespace (CR-MDB-047
    §S2)."""
    if any(ch.isspace() for ch in text):
        return f'"{text}"'
    return text


def read_registry_value(project_root: Path, schema: list[dict], key: str) -> str | None:
    """The value of schema ``key`` recorded in ``project_root``, read from
    the file the schema places it in; None when absent (CR-MDB-043 §S2)."""
    entry = next((e for e in schema if e["name"] == key), None)
    if entry is None:
        raise ScaffoldError(f"{key} is not declared in the project schema")
    path = project_root / entry["file"]
    return _read_env_value(path, key) if path.is_file() else None


def _setup_required(schema: list[dict], registry: dict) -> list[dict]:
    """One row per required capture key still empty after ``init`` — the
    values the user must fill in before the key's readers run (CR-MDB-043
    §S2: CRUCIBLE_PROJECT_KEY is empty until the project is registered
    in Crucible, and is filled in ``.env``)."""
    return [
        {
            "key": e["name"],
            "file": e["file"],
            "note": (f"empty until {e['step']}; fill it in {e['file']} before "
                     f"its readers run: {', '.join(e['readers'])}"),
        }
        for e in schema
        if e["source"] == "capture" and e.get("required") and not registry.get(e["name"])
    ]


def _render_env(schema: list[dict], registry: dict, *, sub: bool = False,
                firmware_dir: str | None = None, maven_dir: str | None = None,
                project_key: str | None = None) -> str:
    """The GITIGNORED, machine-local ``.env`` registry (§S3.1; CR-MDB-094
    §S1.1): the schema's ``.env`` keys in schema order, root or sub-project
    scope (CR-MDB-043 §S2). A non-empty ``firmware_dir`` — the
    ``ARDUINO_CRUCIBLE_PROJECT_DIR`` value the existing root ``.env`` holds —
    is carried over after them: it is no registry key, and nothing adds it
    where it was not (CR-MDB-110 §S1.1). A non-empty ``maven_dir`` — the
    ``CRUCIBLE_MAVEN_DIR`` value it holds, exactly as written — is carried over
    after that, as written, so a value the step refuses stays refused
    (CR-MDB-111 §S1.1). A non-empty ``project_key`` — the ``CRUCIBLE_PROJECT_KEY``
    value it holds — is carried over in the key's own registry line, so a later
    ``project-create`` finds the project by it (CR-MDB-106 §S2.3). A sub-project's
    ``.env`` carries the three values its own existing ``.env`` holds; its registry has no
    ``CRUCIBLE_PROJECT_KEY`` row, so that key is carried after the rows (CR-MDB-123 §S2.2)."""
    carried = ""
    if project_key and sub:
        carried = f"{PROJECT_KEY_KEY}={project_key}\n"
    elif project_key:
        registry = {**registry, PROJECT_KEY_KEY: project_key}
    if firmware_dir:
        carried += (f"{test_declaration.ARDUINO_DIR_VARIABLE}="
                    f"{_quoted_env_value(firmware_dir)}\n")
    if maven_dir:
        carried += f"{test_declaration.MAVEN_DIR_VARIABLE}={maven_dir}\n"
    return (
        "# Project naming registry (gitignored; machine-local).\n"
        + _render_registry(schema, registry, ".env", sub=sub)
        + carried
    )


def _render_env_local(schema: list[dict], registry: dict) -> str:
    """The GITIGNORED ``.env.local`` overlay (§S3.1): the schema's
    ``.env.local`` keys (none today; CR-MDB-043 §S2)."""
    return (
        "# Gitignored overlay for values that stay on this machine;\n"
        "# not part of the project registry (that is .env).\n"
        + _render_registry(schema, registry, ".env.local", sub=False)
    )


#: ``init``'s own ``.gitignore`` lines, outside the managed block (CR-MDB-094 §S1.4).
GITIGNORE_OWN_LINES = (".env.local", ".worktrees/", "__pycache__/", "test-reports/")

#: CR-MDB-094 §S1.2: the managed ``.gitignore`` block's start and end markers.
GITIGNORE_BLOCK_START = "# >>> modelb-axi: generated files, kept out of git"
GITIGNORE_BLOCK_END = "# <<< modelb-axi"

#: CR-MDB-094 §S3.1: the opt-out marker line's prefix, the line after the start marker.
GITIGNORE_TRACKED_PREFIX = "# tracked:"

#: CR-MDB-094 §S1.1: each block line and the path it covers, in the block's order.
GITIGNORE_BLOCK_LINES: tuple[tuple[str, str], ...] = (
    ("/.pi", ".pi"),
    ("/.lean-ctx.toml", ".lean-ctx.toml"),
    ("/.lean-ctx/", ".lean-ctx"),
    (".env", ".env"),
)

#: CR-MDB-094 §S3.1: the paths the ``# tracked:`` marker may name, in the block's order.
GITIGNORE_BLOCK_PATHS: tuple[str, ...] = tuple(path for _line, path in GITIGNORE_BLOCK_LINES)


def parse_tracked_renders(raw: str) -> list[str]:
    """The opt-out paths a ``--tracked-renders`` value or a ``# tracked:`` marker names
    (CR-MDB-094 §S3.1): comma-separated, a trailing slash dropped, returned in the block's
    order. Any other name raises :class:`ScaffoldError` naming the four."""
    names = [part.strip().rstrip("/") for part in raw.split(",")]
    names = [name for name in names if name]
    unknown = [name for name in names if name not in GITIGNORE_BLOCK_PATHS]
    if unknown:
        raise ScaffoldError(
            f"unknown tracked render(s) {', '.join(repr(n) for n in unknown)}; "
            f"the names are {', '.join(GITIGNORE_BLOCK_PATHS[:-1])} and "
            f"{GITIGNORE_BLOCK_PATHS[-1]}"
        )
    return [path for path in GITIGNORE_BLOCK_PATHS if path in names]


def _render_gitignore_block(tracked, held=frozenset()) -> list[str]:
    """The managed block's lines, each ending in a newline, for the opted-out paths
    ``tracked`` (CR-MDB-094 §S1.1/§S1.2/§S3.1), leaving out the block lines the rest of the
    file already ``held`` (CR-MDB-139 item 3). With no line left and no opt-out recorded the
    block is empty: ``[]``, no markers."""
    named = [path for path in GITIGNORE_BLOCK_PATHS if path in tracked]
    body = [f"{GITIGNORE_TRACKED_PREFIX} {', '.join(named)}\n"] if named else []
    body += [line + "\n" for line, path in GITIGNORE_BLOCK_LINES
             if path not in tracked and line not in held]
    if not body:
        return []
    return [GITIGNORE_BLOCK_START + "\n", *body, GITIGNORE_BLOCK_END + "\n"]


def _negates(line: str, pattern: str) -> bool:
    """Whether the ``.gitignore`` line ``line`` (trailing whitespace stripped) negates
    ``pattern`` or a path beneath it (CR-MDB-139 item 3)."""
    if not line.startswith("!"):
        return False
    negated, under = line[1:], pattern.rstrip("/") + "/"
    return negated == pattern or (negated.startswith(under) and len(negated) > len(under))


def _held_gitignore_lines(lines: list[str], found: tuple[int, int] | None) -> frozenset[str]:
    """The block lines the file's own lines hold (CR-MDB-139 item 3): a line outside the
    block, its ending and trailing whitespace stripped, equal to the block line, with no later
    line outside the block negating it or a path beneath it. Lines inside the block hold
    nothing."""
    outside = [line.rstrip() for index, line in enumerate(lines)
               if found is None or not found[0] <= index <= found[1]]
    held = set()
    for pattern, _path in GITIGNORE_BLOCK_LINES:
        if pattern not in outside:
            continue
        last = len(outside) - 1 - outside[::-1].index(pattern)
        if not any(_negates(later, pattern) for later in outside[last + 1:]):
            held.add(pattern)
    return frozenset(held)


def _undone_opt_out_warnings(text: str, tracked, where: str) -> list[str]:
    """One warning for each opted-out path in ``tracked`` whose block line the file's own
    lines hold anyway, so the path stays ignored (CR-MDB-139 item 3)."""
    lines = text.splitlines(keepends=True)
    held = _held_gitignore_lines(lines, _find_gitignore_block(lines, where) if text else None)
    return [f".gitignore records the opt-out of {path} (`{GITIGNORE_TRACKED_PREFIX} {path}`), "
            f"but the project's own line `{pattern}` still ignores it; remove that line to "
            f"track {path}, or drop the opt-out"
            for pattern, path in GITIGNORE_BLOCK_LINES if path in tracked and pattern in held]


def _find_gitignore_block(lines: list[str], where: str) -> tuple[int, int] | None:
    """The ``(start, end)`` indexes of the managed block's marker lines in ``lines``, or
    ``None`` when there is no block. A start marker with no end marker, or a second
    block, raises :class:`ScaffoldError` (CR-MDB-094 §S1.3)."""
    starts = [i for i, ln in enumerate(lines) if ln.rstrip("\r\n") == GITIGNORE_BLOCK_START]
    ends = [i for i, ln in enumerate(lines) if ln.rstrip("\r\n") == GITIGNORE_BLOCK_END]
    if not starts and not ends:
        return None
    if len(starts) > 1 or len(ends) > 1:
        raise ScaffoldError(
            f"{where} holds more than one modelb-axi block; keep one "
            f"`{GITIGNORE_BLOCK_START}` … `{GITIGNORE_BLOCK_END}` block and re-run"
        )
    if not starts or not ends or ends[0] < starts[0]:
        raise ScaffoldError(
            f"{where} has an unclosed modelb-axi block: `{GITIGNORE_BLOCK_START}` needs a "
            f"matching `{GITIGNORE_BLOCK_END}` after it; fix the file and re-run"
        )
    return starts[0], ends[0]


def read_gitignore_tracked(root: Path) -> list[str]:
    """The opt-out the ``.gitignore`` under ``root`` records on its block's ``# tracked:``
    marker (CR-MDB-094 §S1.5/§S3.2): empty with no file, no block or no marker. A malformed
    block or an unknown name raises :class:`ScaffoldError`."""
    path = root / ".gitignore"
    if not path.is_file():
        return []
    lines = _read_gitignore(path).splitlines(keepends=True)
    found = _find_gitignore_block(lines, str(path))
    if found is None:
        return []
    start, end = found
    if start + 1 < end and lines[start + 1].startswith(GITIGNORE_TRACKED_PREFIX):
        return parse_tracked_renders(lines[start + 1][len(GITIGNORE_TRACKED_PREFIX):])
    return []


def _read_gitignore(path: Path) -> str:
    """The ``.gitignore`` at ``path`` exactly as its bytes decode, with no newline
    translation, so a ``\\r\\n`` file is kept byte for byte (CR-MDB-094 §S1.3)."""
    return path.read_bytes().decode("utf-8")


def _gitignore_eol(text: str) -> str:
    """The line ending the lines Model B adds to ``text`` take: ``\\r\\n`` when every
    existing line ends ``\\r\\n``, otherwise ``\\n`` (an empty text, a mixed file and a
    last line with no ending all take ``\\n``)."""
    lines = text.splitlines(keepends=True)
    if lines and all(line.endswith("\r\n") for line in lines):
        return "\r\n"
    return "\n"


def _with_gitignore_block(text: str, tracked, where: str) -> tuple[str, str]:
    """``text`` brought to the managed block, and the action (CR-MDB-094 §S1.3): the
    lines between the markers replaced (``updated``), or the block appended (``added``)
    after one blank line, a missing final newline added first; an empty ``text`` is
    treated as absent and yields the block alone (``created``). The project's lines are
    kept byte for byte; the lines added take :func:`_gitignore_eol`'s ending — the
    file's own when every line ends ``\\r\\n``, otherwise ``\\n``.

    CR-MDB-139 item 3: the block carries only the lines the rest of the file does not
    hold (:func:`_held_gitignore_lines`). With nothing left and no opt-out, no block is
    added, and an existing one is removed with the blank line before it (``removed``)."""
    eol = _gitignore_eol(text)
    lines = text.splitlines(keepends=True)
    found = _find_gitignore_block(lines, where) if text else None
    held = _held_gitignore_lines(lines, found)
    block = [line[:-1] + eol for line in _render_gitignore_block(tracked, held)]
    if not text:
        return "".join(block), "created"
    if found is not None:
        start, end = found
        if not block:
            head = lines[:start]
            if head and not head[-1].strip():
                head = head[:-1]
            return "".join(head + lines[end + 1:]), "removed"
        return "".join(lines[:start] + block + lines[end + 1:]), "updated"
    if not block:
        return text, "unchanged"
    if not text.endswith(("\n", "\r")):
        text += eol
    if lines[-1].strip():
        text += eol
    return text + "".join(block), "added"


def apply_gitignore_block(root: Path, tracked, *, dry_run: bool = False) -> dict:
    """Bring ``root``'s ``.gitignore`` to the managed block for the opted-out paths
    ``tracked`` (CR-MDB-094 §S1.3): create the file, append the block, or replace the
    lines between its markers; the project's own lines are never altered. A second run with
    the same input writes nothing. A malformed block raises :class:`ScaffoldError` before any
    write. Returns ``{"path": ".gitignore", "action":
    created|added|updated|removed|unchanged}``, with a ``warnings`` list only when an opt-out
    is undone by the project's own lines (CR-MDB-139 item 3). With ``dry_run`` the action is
    reported and nothing is written (CR-MDB-082 §S2.2)."""
    path = root / ".gitignore"
    text = _read_gitignore(path) if path.is_file() else ""
    new_text, action = _with_gitignore_block(text, tracked, str(path))
    result: dict = {"path": ".gitignore",
                    "action": "unchanged" if new_text == text else action}
    warnings = _undone_opt_out_warnings(text, tracked, str(path))
    if warnings:
        result["warnings"] = warnings
    if new_text != text and not dry_run:
        atomic_write(path, new_text.encode("utf-8"))
    return result


def _gitignore_with_own_lines(text: str) -> str:
    """An existing ``.gitignore``'s ``text`` with each of ``init``'s own lines it lacks
    added once, after one blank line (CR-MDB-094 §S1.4): appended, or, when ``text``
    already holds Model B's block, inserted before the block with one blank line after
    them, so a file ending with the block still does. The lines added take
    :func:`_gitignore_eol`'s ending. An empty ``text`` gets :func:`_render_gitignore`'s
    own part."""
    if not text:
        return _render_gitignore_own()
    lines = text.splitlines(keepends=True)
    present = {ln.rstrip("\r\n") for ln in lines}
    missing = [ln for ln in GITIGNORE_OWN_LINES if ln not in present]
    if not missing:
        return text
    eol = _gitignore_eol(text)
    added = "".join(ln + eol for ln in missing)
    found = _find_gitignore_block(lines, ".gitignore")
    if found is not None:
        start = found[0]
        head = "".join(lines[:start])
        if head and lines[start - 1].strip():
            head += eol
        return head + added + eol + "".join(lines[start:])
    if not text.endswith("\n"):
        text += eol
    if lines[-1].strip():
        text += eol
    return text + added


def _render_gitignore_own() -> str:
    """``init``'s own ``.gitignore`` lines and their comments (§S3.5; CR-MDB-031
    §S0.1/§S3; CR-MDB-094 §S1.4)."""
    return (
        "# Machine-local overlay (values that stay on this machine) — never committed.\n"
        ".env.local\n"
        "\n"
        "# CR worktrees live inside the repo (inheriting Pi's project trust).\n"
        ".worktrees/\n"
        "\n"
        "# Tooling debris.\n"
        "__pycache__/\n"
        "test-reports/\n"
    )


def _render_gitignore(tracked=(), existing: str | None = None) -> str:
    """``.gitignore`` incl. ``.env.local`` and the in-repo worktree
    segment ``.worktrees/`` (§S3.5; CR-MDB-031 §S0.1/§S3), ending with the
    managed block for the opted-out paths ``tracked``. ``existing``, a
    ``.gitignore`` already in the target, is kept byte for byte, each own
    line it lacks appended once before the block (CR-MDB-094 §S1.4)."""
    # The managed block keeps the machine-specific renders (`.pi`, the lean-ctx
    # config, every `.env`) out of git (CR-MDB-094 §S1.1, replacing CR-MDB-030 §S6).
    own = _render_gitignore_own() if existing is None else _gitignore_with_own_lines(existing)
    return _with_gitignore_block(own, tracked, ".gitignore")[0]


def _remediation_first(tools: dict, rid: str, label: str) -> str:
    """The lead of a setup task for tool ``rid``: its remediation when
    ``tools`` records it absent, else nothing (CR-MDB-045 §S5)."""
    if tools.get(rid) != TOOL_ABSENT:
        return ""
    return f"{label} is absent — first: {requirements.requirement(rid)['remediation']}. Then: "


def _render_setup_section(mode: str, sandesh_project: str, tools: dict | None = None,
                          token: str = "", stacks: tuple[str, ...] | list[str] = (),
                          release_setup: tuple[str, ...] | list[str] = (),
                          no_commit: bool = False, key_done: bool = False,
                          meta_done: bool = False,
                          production_branch: str = workflows.DEFAULT_PRODUCTION_BRANCH) -> str:
    """The root ``AGENTS.md``'s ``## Setup`` section (CR-MDB-048 §S2): the
    setup tasks the retired queue README carried, as they stood — the dated
    scaffold line, the Crucible registration task naming its routes —
    ``modelb-axi init --register`` for a new project, or ``project-create …
    --write-env`` with the project's client (CR-MDB-106 §S3.1) — in multi
    mode the Sandesh task naming
    the project's Sandesh id and Mainline address from ``SANDESH_PROJECT``
    (CR-MDB-043 §S2, CR-MDB-047; bootstrap registers the address in every
    session, CR-MDB-106 §S3.4), and the ``REPO_OWNER`` check. Where
    ``tools`` records Sandesh or Crucible absent, its setup task names the
    tool's remediation first (CR-MDB-045 §S5).

    CR-MDB-057 §S3: directly after the Crucible registration task (and
    before the Sandesh task in multi mode), the ``project-meta`` task —
    register the orchestrator, ``"$WORKFLOW_ORCHESTRATOR"`` (CR-MDB-118
    §S1.2), as ``ORCHESTRATOR``, then mirror the root ``.env``'s keys but
    ``CRUCIBLE_PROJECT_KEY`` with ``project-meta --set``, re-run whenever
    ``.env`` changes; Crucible's remediation first when it is absent.

    CR-MDB-118 §S1.2 (ruling 5): in every mode, after the ``project-meta``
    task, the direnv task — install direnv and its shell hook, then
    ``direnv allow`` in each directory with an ``.envrc``. The multi-mode
    Sandesh task's Track launch (:func:`_track_launch`) sets the Track's
    ``WORKFLOW_ORCHESTRATOR`` beside its ``SANDESH_ADDRESS``.

    CR-MDB-063 §S4: when ``stacks`` include ``python``, one unchecked task
    to create the python test interpreter, after the ``project-meta`` task
    and the Sandesh task (multi mode), before the ``REPO_OWNER`` check. Its
    commands are :data:`modelb_axi.requirements.PYTHON_VENV_ROUTE`, read at
    call time (never a copied string); no python stack, no task.

    CR-MDB-068 §S5: each of ``release_setup`` (:func:`release_setup_tasks`) as one
    unchecked task, after the python task, before the ``REPO_OWNER`` check.

    CR-MDB-100 §S5.3: when ``init`` has not run ``git flow init -d`` itself
    (:func:`_git_flow_task`), the git flow task, after the direnv task and
    before the Sandesh task.

    CR-MDB-084 §S4.1: when ``stacks`` include ``arduino``, the arduino client's
    keys task (:data:`ARDUINO_KEYS_TASK`), directly after the direnv task; no
    arduino stack, no task.

    CR-MDB-106 §S2.1/§S2.2: ``key_done`` renders the registration task done and
    dated (the root ``.env`` holds the project key after ``project-create``), and
    ``meta_done`` the ``project-meta`` task (``project-create`` registered the
    project, its orchestrator and its metadata)."""
    today = datetime.date.today().isoformat()
    tools = tools or {}
    orchestrator = f'"${ORCHESTRATOR_KEY}"'
    project_meta_task = (
        f"- [ ] {_remediation_first(tools, 'crucible', 'Crucible')}"
        "Once the key is filled, register the orchestrator "
        f"(`register --agent {orchestrator} --role ORCHESTRATOR`), then mirror the root "
        "`.env`'s keys, except `CRUCIBLE_PROJECT_KEY` and `MODELB_VERSION`, with "
        f"`project-meta --set KEY=VALUE … --agent {orchestrator}`; re-run it whenever "
        "`.env` changes\n"
    )
    registration_task = (
        f"- [ ] {_remediation_first(tools, 'crucible', 'Crucible')}"
        "Register the project on the Crucible board, which writes its key into "
        "`.env` (`CRUCIBLE_PROJECT_KEY=`): `modelb-axi init --register` for a new "
        "project, or `project-create … --write-env` with the project's client\n"
    )
    if key_done:
        registration_task = _task_done(registration_task, today)
    if meta_done:
        project_meta_task = _task_done(project_meta_task, today)
    direnv_task = (
        "- [ ] Install direnv and its shell hook (`direnv hook fish | source`, or "
        '`eval "$(direnv hook bash)"`), then run `direnv allow` in each '
        "directory with an `.envrc` (it loads `.env`, exporting "
        f"`{ORCHESTRATOR_KEY}` and `SANDESH_ADDRESS`)\n"
    )
    sandesh_task = (
        f"- [ ] {_remediation_first(tools, 'sandesh', 'Sandesh')}"
        f"Sandesh setup + register (`{sandesh_project}`, "
        f"`Mainline - {sandesh_project}`) — "
        "bootstrap registers the address in every session; "
        f"launch a Track with {_track_launch(token, sandesh_project)}\n"
        if mode != "solo" else ""
    )
    release_tasks = "".join(f"- [ ] {task}\n" for task in release_setup)
    python_task = ""
    if "python" in stacks:
        commands = ", then ".join(f"`{command}`" for command in requirements.PYTHON_VENV_ROUTE)
        python_task = (
            "- [ ] Create the python test interpreter: from the project root, run "
            f"{commands} — the python client runs the tests under `.venv/bin/python` when "
            "it exists; `coverage` is needed for its coverage runs, `regression --coverage` "
            "and `pre-merge-gate`\n"
        )
    return (
        "## Setup\n"
        "Pre-wave tasks — not a wave; a wave is a grouping of CRs.\n"
        "\n"
        f"- [x] Scaffold via `modelb-axi init` — {today}\n"
        f"{registration_task}"
        f"{project_meta_task}"
        f"{direnv_task}"
        f"{ARDUINO_KEYS_TASK if 'arduino' in stacks else ''}"
        f"{_git_flow_task(tools, no_commit, production_branch)}"
        f"{sandesh_task}"
        f"{python_task}"
        f"{release_tasks}"
        "- [ ] Confirm the remote owner matches `REPO_OWNER` in `.env` "
        "before the first wave-boundary gate\n"
    )


def _task_done(task: str, today: str) -> str:
    """An unchecked Setup task line rendered done: ``- [x]``, its words kept, dated
    ``today`` (CR-MDB-106 §S2.1)."""
    return f"- [x] {task.removeprefix('- [ ] ').rstrip(chr(10))} — {today}\n"


#: The arduino client's keys task (CR-MDB-084 §S4.1; DN-multi-harness-deploy-model
#: §D21 as amended by ruling R4): the client reads the board, the CLI and the
#: project directory from its environment, which direnv loads from the root ``.env``.
ARDUINO_KEYS_TASK = (
    "- [ ] Set the arduino client's keys in the root `.env`: `ARDUINO_FQBN`, the board's FQBN "
    "(`arduino-cli board listall` prints them), and `ARDUINO_CLI`, the `arduino-cli` command "
    "(`arduino-cli` when it is on `PATH`); when the firmware is not at the root, also "
    "`ARDUINO_CRUCIBLE_PROJECT_DIR`, the firmware's directory relative to the root, which must be "
    "a declared sub-project holding its own `.env`; restart Pi after changing `.env`\n"
)

#: The requirement id of git flow (CR-MDB-100 §S5.1).
GIT_FLOW_ID = "git-flow"

#: The command ``init`` runs, or the Setup section asks for (CR-MDB-100 §S5).
_GIT_FLOW_INIT = ("flow", "init", "-d")


def _runs_git_flow_init(tools: dict | None, no_commit: bool) -> bool:
    """Whether ``init`` runs ``git flow init -d`` itself (CR-MDB-100 §S5.2):
    after its commit, with git-flow recorded present."""
    return not no_commit and (tools or {}).get(GIT_FLOW_ID) == TOOL_PRESENT


def _git_flow_task(tools: dict | None, no_commit: bool,
                   production_branch: str = workflows.DEFAULT_PRODUCTION_BRANCH) -> str:
    """The Setup section's git flow task (CR-MDB-100 §S5.3); empty when
    ``init`` runs ``git flow init -d`` itself. It names ``production_branch``, the project's
    recorded production branch (CR-MDB-123 §S3.2)."""
    if _runs_git_flow_init(tools, no_commit):
        return ""
    before_first_commit = (
        "before your first commit, run `git flow init -d`. It makes an empty initial "
        f"commit on `{production_branch}` and `develop`; then commit the scaffold on "
        f"`develop`. If you have already committed, run `git branch {production_branch}` first"
    )
    if (tools or {}).get(GIT_FLOW_ID) == TOOL_PRESENT:
        return f"- [ ] Initialise git flow: {before_first_commit}\n"
    remediation = requirements.requirement(GIT_FLOW_ID)["remediation"]
    then = (f"then, {before_first_commit}" if no_commit
            else "then run `git flow init -d` in the project root")
    return f"- [ ] Initialise git flow: {remediation}; {then}\n"


#: Pi reads ``AGENTS.md`` natively, so the scaffold emits no anchor file
#: and notes that fact (§S3.3).
_PI_ANCHOR_NOTE = (
    "- pi (pi.dev): reads `AGENTS.md` natively — no separate anchor file "
    "emitted."
)


def _render_capability_contract(
    stacks: list[str], harnesses: tuple[str, ...] = (), states: dict | None = None,
) -> str:
    """The capability contract (CR-MDB-036 §S6; CR-MDB-045 §S5), rendered
    from :mod:`modelb_axi.requirements` at call time (never hand-copied)
    and from ``states`` — each recorded key's state, as
    :func:`_tool_key_states` reads it (a key it lacks is unknown). One line
    per tool, in requirement order: each always-scoped row, then for the
    project's own stacks the Crucible client and each toolchain probe. A
    line names the tool and its state, and the remediation where it is not
    present. A toolchain probe of the same name as an always-scoped row
    (``python3``) is merged into that row's line, which takes the worse of
    their states. The Crucible clients are grouped by state, one line per
    group. Unselected stacks are not mentioned.

    CR-MDB-125 §S1: the ``crucible-client`` row writes one line per group of
    selected stacks whose clients share a state, naming the group's stacks
    (``arduino, bun clients, recommended``) and the remediation once.

    CR-MDB-063 §S3: the merged ``python3`` line is labelled
    ``<policy>; <stacks> toolchain`` with every selected stack carrying the
    probe, in selection order. It names the probe's remediation (``uv python
    install --default``) when a stack's ``<stack>.python3`` state is
    non-present and ranks at least as bad as the row's own (ties included),
    else the row's."""
    states = states or {}
    lines: list[str] = []

    def line(name: str, label: str, state: str, remediation: str) -> None:
        tail = "" if state == TOOL_PRESENT else f" — {remediation}"
        lines.append(f"- `{name}` ({label}): {state}{tail}")

    def worst(found: list[str]) -> str:
        return max(found, key=_TOOL_RANK.__getitem__)

    # name -> (the selected stacks carrying it, its first probe, their states)
    probes: dict[str, tuple[list[str], dict, list[str]]] = {}
    for stack in stacks:
        for probe in requirements.STACK_TOOLCHAINS.get(stack, ()):
            first = probes.setdefault(probe["name"], ([], probe, []))
            first[0].append(stack)
            first[2].append(states.get(f"{stack}.{probe['name']}", TOOL_UNKNOWN))
    for row in requirements.REQUIREMENTS:
        if row["scope"] == "always":
            remediation = (f"`{row['remediation']}`" if row["tier"] == 1
                           else row["remediation"])
            own = states.get(row["id"], TOOL_UNKNOWN)
            label, found = row["policy"], [own]
            merged = probes.pop(row["id"], None)
            if merged is not None:
                label = f"{label}; {', '.join(merged[0])} toolchain"
                found += merged[2]
                if any(s != TOOL_PRESENT and _TOOL_RANK[s] >= _TOOL_RANK[own]
                       for s in merged[2]):
                    remediation = merged[1]["remediation"]
            line(row["id"], label, worst(found), remediation)
        elif row["scope"] == requirements.NO_MISTAKES_PI_SCOPE:
            # CR-MDB-095 §S1.6: a line only when a verdict is recorded.
            if row["id"] in states:
                line(row["id"], row["policy"], states[row["id"]], row["remediation"])
        elif row["id"] == "crucible-client":
            # CR-MDB-125 §S1: one line per group of the selected stacks whose
            # clients share a state (the row's remediation is shared), in
            # selection order of each group's first stack.
            groups: dict[str, list[str]] = {}
            for stack in (s for s in stacks if s in row["scope"]):
                groups.setdefault(states.get(f"{stack}.client", TOOL_UNKNOWN),
                                  []).append(stack)
            for state, members in groups.items():
                noun = "client" if len(members) == 1 else "clients"
                line(row["id"], f"{', '.join(members)} {noun}, {row['policy']}",
                     state, row["remediation"])
        elif row["id"] == "toolchain":
            for name, (carriers, probe, found) in probes.items():
                line(name, f"{carriers[0]} toolchain", worst(found), probe["remediation"])
    if "pi" in harnesses:
        # CR-MDB-037 §S4: Pi loads .pi/extensions only in a trusted project.
        # CR-MDB-085 §S1.5: nor its stack skills under `.agents/skills/`.
        # CR-MDB-095 §S3.2: `init` and `agents` record the root as trusted;
        # CR-MDB-082 §S1.6: `migrate` too.
        lines.append(
            "- project trust (Pi): this project's hooks and permission "
            "policy under `.pi/extensions/`, and its stack skills under "
            "`.agents/skills/`, load only in a trusted project; `init`, "
            "`modelb-axi agents` and `modelb-axi migrate` record the project "
            "root as trusted unless "
            "a saved `false` stands; otherwise run `/trust` in Pi from the "
            "project root"
        )
    return (
        "## Harness capability contract (from the installation's recorded verdicts)\n"
        "Each line names a tool this project's assets need, its state as the "
        "installation recorded it, and how to provide it when it is not present; "
        "a tool with no recorded verdict is unknown until the installer is re-run.\n"
        + "\n".join(lines) + "\n"
    )


def _render_lean_ctx_section(category: str) -> str:
    """The lean-ctx section of a project's ``AGENTS.md``, for the
    orchestrator working it (CR-MDB-045 §S4, CR-MDB-088 §S2): cached reads
    and the compressed shell, AXI commands run raw and the context ledger
    left alone (CR-MDB-090 §S5), where execution knowledge is kept, and the
    store's verbs — the scoped restore, the listing and the rewrite of the
    kept restored facts first."""
    return (
        "## lean-ctx (for the orchestrator working this project)\n"
        "- Prefer lean-ctx's cached reads and compressed shell over the "
        "harness's built-in read and shell tools.\n"
        # CR-MDB-090 §S5: the tool form, and the machine-wide context ledger.
        "- Run AXI commands through `ctx_shell` with `raw=true`. When Pi "
        "truncates a run, read the envelope whole from the full-output file "
        "its notice names. lean-ctx's context ledger is machine-wide: ignore "
        "its evict hints, and never evict or reset it.\n"
        # CR-MDB-092 §S7.2: the reach tools, the profile that serves them, and
        # a sub-agent's tools coming only from its definition's `tools:`.
        "- **Reach tools** for gap analysis, the spec pre-review and close-out: "
        "`ctx_graph` (`action=impact`; `action=diff`, `since=<base>`), "
        "`ctx_callgraph` (`action=callers`), `ctx_explore` and `ctx_compose`. "
        "lean-ctx serves `ctx_graph` and `ctx_explore` only under its `standard` "
        "or `power` tool profile (or a `tools_enabled` list naming them). A "
        "sub-agent has only the tools its definition's `tools:` lists; a "
        "`general-purpose` dispatch gets the tools of the project's "
        "`general-purpose.md`.\n"
        # CR-MDB-105 §S2.3: outside the project, the built-in read tools;
        # CR-MDB-121 §S3: the shell gate replaces the known-gap sentence.
        "- Outside the project folder, read with the built-in `read`, `grep`, "
        "`find` and `ls`. The permission policy lets lean-ctx's file tools read "
        "outside the project only where writing is allowed too: "
        "pi-permission-system checks an extension tool in both directions. "
        "`ctx_shell` and `process` are checked as shells, like `bash`: a path a "
        "command reads needs a folder where reading is allowed, and a path it "
        "writes needs a folder where writing is allowed. A command sets a variable with a "
        "`NAME=value` prefix, or passes `ctx_shell`'s `env` and `timeout` "
        "arguments, rather than running through `env` or `timeout`, which would "
        "ask.\n"
        "- Keep this project's execution knowledge in lean-ctx's knowledge "
        f"store under the category `{category}` (`KNOWLEDGE_CATEGORY` in `.env`), "
        "through the session's `ctx_knowledge` tool. Never use the "
        "`lean-ctx knowledge` CLI: its project does not follow the working "
        "directory.\n"
        "- **Restore.** At bootstrap, Mainline or Solo restores the category's "
        "archived facts with `ctx_knowledge` `action=restore`, `store=facts` "
        f"and `query={category}`, and repeats it "
        "until it restores nothing (each restore returns at most 50 items). The "
        "query is a substring match on each archived fact's category, key and "
        "value, through an archive shared between projects, so a scoped restore "
        "can still bring in another project's facts under the same or a "
        "containing name; such a fact is removed at reconciliation and reported. "
        "Never restore unscoped: that restores every store, and other projects' "
        "archived facts. A Track never restores.\n"
        # CR-MDB-107 §S2: the listing read whole, page by page.
        "- **List.** List the category with `action=recall`, "
        f"`category={category}` and `limit=200`. While the answer has "
        "`→ more: … offset=<n>`, list again with that `offset`. The "
        "category is kept to 10 facts. When the answer shows fewer facts than "
        "its total and has no `→ more` line, report it to the user: on "
        "lean-ctx older than 3.12.5, with the remediation `lean-ctx update` and "
        "then a session restart; otherwise, as facts the store withheld. A "
        "Track only lists.\n"
        # CR-MDB-107 §S4.3: a rewrite's answer is checked.
        "- **Rewrite first.** The restored facts are those the listing shows "
        "below 30% confidence. Decide each fact's outcome first; "
        "then, before any other write, rewrite each restored fact that is kept "
        "with `action=remember` under its key; only then make the "
        "reconciliation's removals and other rewrites. A rewrite that changes "
        "a fact's text must answer `Updated`. An answer `Confirmed` may have "
        "kept the old text: remove the fact with `action=remove`, then remember "
        "it again with `action=remember`, which must answer `Remembered`. "
        "Report any other answer to the user. Re-confirming a restored fact "
        "rewrites the same text, so its answer is `Confirmed`. A fact a rewrite archives "
        "again is restored by its key, with `action=restore`, `store=facts` "
        f'and `query="{category} <key>"`, and rewritten at once. Every `remember` '
        "and `remove` archives each fact still below the store's 0.3 archive "
        "threshold (a restore runs no lifecycle), and `action=feedback` does not "
        "lift a fact over that threshold.\n"
        # CR-MDB-091 §S4: the project config — no `lean-ctx trust` needed,
        # lean-ctx's decision and not Pi's `/trust`, Model B's to re-render.
        "- The repository root's `.lean-ctx.toml` sets the knowledge store's "
        "fact cap and turns automatic consolidation off. It needs no "
        "`lean-ctx trust`, and it is Model B's: `modelb-axi agents` re-renders "
        "it. A security-sensitive key added to it by hand applies only after "
        "`lean-ctx trust`, which is lean-ctx's own decision and not Pi's "
        "`/trust`. A hand-edited file is left alone by `modelb-axi agents` "
        "unless `--force-managed`, which replaces it and drops the added keys.\n"
    )


def _stack_skill_clause(names: list[str], bundles: list[str] | None = None) -> str:
    """CR-MDB-085 §S1.5: the stack line's stack-skill clause — the declared
    skills of the stack, or nothing for a stack that declares none.

    CR-MDB-120 §S2.4: beside them, the stack's rendered per-project
    ``bundles`` (its report bundle, and ``code-health`` for rust), named as
    skills; nothing for a stack that has none."""
    parts = []
    if names:
        noun = "stack skill" if len(names) == 1 else "stack skills"
        parts.append(f"{', '.join(f'`{n}`' for n in names)} {noun}")
    if bundles:
        noun = "skill" if len(bundles) == 1 else "skills"
        parts.append(f"{', '.join(f'`{n}`' for n in bundles)} {noun}")
    return "".join(f"{part} and " for part in parts)


def _render_agents_md(
    name: str, token: str, acronym: str, mode: str, owner: str,
    stacks: list[str], harnesses: list[str], knowledge_category: str,
    sandesh_project: str | None = None, states: dict | None = None,
    tools: dict | None = None, release_setup: list[str] | None = None,
    stack_skill_names: dict[str, list[str]] | None = None,
    bundle_names: dict[str, list[str]] | None = None,
    no_commit: bool = False,
    key_done: bool = False,
    meta_done: bool = False,
    production_branch: str = workflows.DEFAULT_PRODUCTION_BRANCH,
) -> str:
    """Project ``AGENTS.md`` override (§S3.3/§S3.8): identity from the
    registry, the design-reference lines (the retired queue README's
    header slots, CR-MDB-048 §S2), workflow rules (incl. the post-036
    run-context note — workflow cycle env vars are never hand-set, and this
    file must not name them), the ``## Setup`` section from ``tools``
    (:func:`_render_setup_section`), stack-derived skill freeze,
    per-installed-harness anchor notes, the capability contract from the
    recorded ``states``, the lean-ctx section for ``knowledge_category`` —
    rendered for every project, whatever the lean-ctx verdict (CR-MDB-088
    §S1.3; CR-MDB-045 §S5) — and the generator note.

    CR-MDB-085 §S1.5: a stack's line names its stack skill only where
    ``stack_skill_names`` (stack -> the declared skills naming it) declares
    one; a stack without one names no stack skill.

    CR-MDB-120 §S2.4: a stack's line also names the per-project bundles
    ``bundle_names`` (stack -> its rendered bundles) gives it.

    CR-MDB-106 §S2: ``key_done``/``meta_done`` pass to the Setup section.

    CR-MDB-119 §S4: the Workflow rules carry the rule for learning a tool by
    running it, as a top-level rule.

    CR-MDB-124 §S1/§S2: the tool-learning rule's bullet also carries the rule
    for who removes a temporary file (one bullet keeps the file within its
    line budget).

    CR-MDB-123 §S3.2: ``production_branch`` passes to the Setup section's git flow task.

    CR-MDB-125 §S1: the run-context rule is part of the board bullet, and the
    Sandesh project and address are one identity bullet, every fact kept (the
    render fits its 100-line budget for the largest input)."""
    orchestrator = _workflow_orchestrator(mode, token)
    sandesh_line = (
        f"- Sandesh project: `{sandesh_project}` (`SANDESH_PROJECT`; addresses "
        f"`Mainline - {sandesh_project}` / `Track <N> - {sandesh_project}`); "
        f"`SANDESH_ADDRESS` in `.env` is `Mainline - {sandesh_project}`, "
        "loaded by direnv through `.envrc`; a Track launches with "
        f"{_track_launch(token, sandesh_project)}.\n"
        if sandesh_project else ""
    )
    stack_lines = "\n".join(
        f"- {stack}: use the "
        f"{_stack_skill_clause((stack_skill_names or {}).get(stack, []),
                               (bundle_names or {}).get(stack, []))}"
        f"generated RED/GREEN/VERIFY/FIX agents, rendered at scaffold time; re-render "
        f"them with `modelb-axi agents`."
        for stack in stacks
    )
    anchor_lines = [_PI_ANCHOR_NOTE] if "pi" in harnesses else []
    return (
        f"# {name} — project AGENTS.md\n"
        "\n"
        "Project-level conventions for every session/agent working this "
        "repo. Scaffolded by `modelb-axi init`.\n"
        "\n"
        "## Design references\n"
        "- Design contract: _fill in (`docs/research/PRD-….md`)_\n"
        "- Evidence base: _fill in_\n"
        "- Ontology: `~/.agents/skills/model-b/SKILL.md`\n"
        "\n"
        "## Identity & naming (registry: `.env` at the project root)\n"
        f"- Project **{name}** · token `{token}` · acronym `{acronym}` · "
        f"owner `{owner}`.\n"
        f"- Orchestrator: `{ORCHESTRATOR_KEY}` in `.env` is `{orchestrator}`; mode: "
        f"`{ORCHESTRATION_MODE_KEY}` in `.env` is `{mode}` (mode-aware — solo "
        "`vidushi-<token>`, multi `Mainline-<token>`; a Track sets `track<N>-<token>` "
        "at launch).\n"
        f"- CR ids: `CR-{acronym}-NNN`. Crucible agentIds follow the stack "
        "client's agent-naming header — never improvised; see the "
        "`crucible` skill's Identity section.\n"
        f"{sandesh_line}"
        "\n"
        "## Workflow rules\n"
        "- A **wave** is a grouping of CRs marking an execution boundary; "
        "setup tasks and releases are NOT waves.\n"
        "- The Crucible board holds the queue and the execution state "
        "(plans, cycles, milestones); `docs/changes/` holds the specs. "
        "Workflow cycle context is attached by "
        "the tooling at ingest time — never hand-export cycle identifiers "
        "into the environment or into this file.\n"
        "- Register the project on the Crucible board with `modelb-axi init "
        "--register`; a project scaffolded without it, or whose registration "
        "failed, completes it from the Setup section below.\n"
        "- An axi CLI, a harness extension's tool or an MCP tool is learned by "
        "calling it and following what it answers (its `--help`, and its "
        "envelope's `error`, `help[]` and `warnings`); its source, its checkout "
        "and its installed package directory are never read; a tool that is not "
        "installed is reported to the user. Scratch files go under `/tmp`; a temporary file or folder created "
        "anywhere else is removed by whoever created it as soon as its purpose "
        "is met, and one a sub-agent creates to pass its findings to the "
        "orchestrator is removed by the orchestrator once it has read it.\n"
        "\n"
        + _render_setup_section(mode, sandesh_project or "", tools, token, stacks,
                                release_setup or (), no_commit=no_commit,
                                key_done=key_done, meta_done=meta_done,
                                production_branch=production_branch)
        + "\n"
        f"## Skill freeze (derived from --stacks: {', '.join(stacks)})\n"
        f"{stack_lines}\n"
        "\n"
        f"## Harness anchors (installed set: {', '.join(harnesses)})\n"
        + "\n".join(anchor_lines) + "\n"
        "\n"
        + _render_capability_contract(stacks, tuple(harnesses), states)
        + "\n"
        + _render_lean_ctx_section(knowledge_category) + "\n"
        + "## Generator note\n"
        "- Agents regenerate from the INSTALLATION's generator assets — "
        "never from a per-project copy.\n"
    )


def _render_sub_agents_md(
    name: str, sub: str, token: str, acronym: str, knowledge_category: str,
) -> str:
    """Per-sub-project ``AGENTS.md`` override (§S3 monorepo); it always
    carries its own lean-ctx section for ``knowledge_category`` — the
    category in the sub-project's own ``.env`` (CR-MDB-088 §S1.3)."""
    lean_ctx = "\n" + _render_lean_ctx_section(knowledge_category)
    return (
        f"# {name} / {sub} — sub-project AGENTS.md\n"
        "\n"
        f"Sub-project override for `{sub}/` (token `{token}`, acronym "
        f"`{acronym}`). Tools resolve THIS directory's `.env` registry — "
        "never the repo root's on this sub-project's behalf. Repo-wide "
        "conventions live in the root `AGENTS.md`.\n"
        + lean_ctx
    )


# CR-MDB-015 §S5 hook-selection table (stack/mode-derived). Pinned rows
# (CR text + the C3 RED tests): the cargo guard iff a rust stack; the mvn
# guard iff a java/quarkus stack; the python runner guard
# (`block-direct-python-test`) iff a python stack and the bun runner guard
# (`block-direct-bun-test`) iff a bun stack, each `pre-tool-use` / `bash` /
# `core` / `closed` (CR-MDB-062 §S7); the git flow guard (`block-raw-git-flow`,
# `pre-tool-use` / `bash` / `core` / `closed`) for every stack and both modes,
# after the stack guards and before the multi-mode guards (CR-MDB-100 §S2);
# the worktree + CR-completion guards iff multi mode; ambient-board-status always. Unpinned row — this slice's
# documented choice: `post-regression-disk-reminder` is a stack-neutral AND
# mode-neutral workflow-hygiene hook (the post-regression disk reminder
# applies to solo and multi projects alike), so it is emitted ALWAYS.
#
# matcher vocabulary: every matcher names the NEUTRAL tool class of
# hooks-src/schema.md (`bash`, `write|edit`), never a harness's own tool
# name (CR-MDB-030 §S4).
#
# fail_direction choice: every scaffold-emitted security-class (block-*)
# guard is `closed` (CR-MDB-030 §S6) — Pi, the only roster harness,
# honours it.


def _hook_instances(stacks: list[str], mode: str) -> list[dict]:
    """Neutral-schema (v1) hook instances for this project's stack/mode
    selection, per the table above."""
    instances: list[dict] = [
        {
            "event": "session-start",
            "command": "ambient-board-status",
            "tier": "core",
            "timeout": 10,
        },
        {
            "event": "post-tool-use",
            "matcher": "bash",
            "command": "post-regression-disk-reminder",
            "tier": "core",
        },
    ]
    if "rust" in stacks:
        instances.append({
            "event": "pre-tool-use",
            "matcher": "bash",
            "command": "block-direct-cargo-test",
            "tier": "core",
            "fail_direction": "closed",
        })
    if {"java", "quarkus"} & set(stacks):
        instances.append({
            "event": "pre-tool-use",
            "matcher": "bash",
            "command": "block-direct-mvn-test",
            "tier": "core",
            "fail_direction": "closed",
        })
    # CR-MDB-062 §S7: each test-runner guard exactly for its stack.
    for stack, command in (
        ("python", "block-direct-python-test"),
        ("bun", "block-direct-bun-test"),
    ):
        if stack in stacks:
            instances.append({
                "event": "pre-tool-use",
                "matcher": "bash",
                "command": command,
                "tier": "core",
                "fail_direction": "closed",
            })
    # CR-MDB-100 §S2: the git flow guard for every stack and both modes, after
    # the stack guards and before the multi-mode guards.
    instances.append({
        "event": "pre-tool-use",
        "matcher": "bash",
        "command": "block-raw-git-flow",
        "tier": "core",
        "fail_direction": "closed",
    })
    if mode != "solo":
        instances.append({
            "event": "pre-tool-use",
            "matcher": "write|edit",
            "command": "block-write-outside-worktree",
            "tier": "core",
            "fail_direction": "closed",
        })
        instances.append({
            "event": "pre-tool-use",
            "matcher": "bash",
            "command": "block-cr-completed-without-spec-update",
            "tier": "core",
            "fail_direction": "closed",
        })
    return instances


#: Instance-TOML field order (schema.md v1 field listing).
_INSTANCE_FIELD_ORDER = (
    "event", "matcher", "command", "tier", "timeout", "fail_direction",
)


def _render_instance_toml(instance: dict) -> str:
    """One neutral-schema instance as TOML. String values go through
    ``config._toml_string`` — the package's one TOML string writer
    (CR-MDB-033 §S5) — so any quote, backslash or control character
    is escaped; ints are written bare. The first line is the hooks'
    ownership marker, the second the schema line (CR-MDB-082 §S3.1)."""
    lines = ["# neutral hook schema v1 (see the installation's hooks-src/schema.md)."]
    for field in _INSTANCE_FIELD_ORDER:
        value = instance.get(field)
        if value is None:
            continue
        if isinstance(value, int):
            lines.append(f"{field} = {value}")
        else:
            lines.append(f"{field} = {_toml_string(str(value))}")
    rel = f"{_HOOK_INSTANCES_DIR}/{instance['command']}.toml"
    return hooks.marked(rel, "\n".join(lines) + "\n")


#: The project-relative homes of the hook wiring (CR-MDB-082 §S3).
_HOOK_INSTANCES_DIR = "hooks/instances"
_HOOK_EXTENSIONS_DIR = ".pi/extensions"
_HOOKS_README = "hooks/README.md"
#: Two orchestration modes covering every mode's hook set (CR-MDB-082 §S3.4).
_HOOK_MODES = ("solo", "multi:2")


def _hook_command_set() -> set[str]:
    """Model B's command set (CR-MDB-082 §S3.4): the union of the commands
    :func:`_hook_instances` returns over every stack in ``KNOWN_STACKS`` and
    both modes."""
    return {instance["command"]
            for stack in KNOWN_STACKS for mode in _HOOK_MODES
            for instance in _hook_instances([stack], mode)}


def _render_hook_files(
    instances: list[dict], harnesses: list[str], scripts_root: Path,
) -> dict[str, str]:
    """Every hook file ``init`` writes for ``instances``, in memory, keyed by
    project-relative path (CR-MDB-082 §S3.2): each instance's TOML, the
    wiring :func:`modelb_axi.hooks.render_wiring` renders for the roster
    harnesses, and ``hooks/README.md``. A schema-invalid instance raises
    :class:`ValueError` before anything is returned. Writes nothing."""
    roster_harnesses = [h for h in harnesses if h in HARNESS_ROSTER_IDS]
    wiring = hooks.render_wiring(instances, roster_harnesses, scripts_root)
    texts = {f"{_HOOK_INSTANCES_DIR}/{i['command']}.toml": _render_instance_toml(i)
             for i in instances}
    texts.update(wiring)
    texts[_HOOKS_README] = _render_hooks_readme(
        hooks.wiring_report(wiring, roster_harnesses), instances, harnesses)
    return texts


def _place_hook_files(root: Path, texts: dict[str, str], force_managed: bool,
                      report: dict, *, dry_run: bool = False) -> dict:
    """Place the rendered hook files under ``root`` by the ownership rules
    (``agents.place_owned`` classifying by :func:`modelb_axi.hooks.ownership_state`:
    a legacy file is ``adopted``), then remove each Model B hook file the
    rendering no longer selects (CR-MDB-082 §S3.3/§S3.4). Only the top-level
    ``.pi/extensions/<c>.ts`` and ``hooks/instances/<c>.toml`` with ``<c>`` in
    :func:`_hook_command_set` and not rendered are candidates: an intact or
    legacy one is deleted and reported ``removed``, a hand-modified one
    ``skipped`` unless ``force_managed``, an unmanaged one never touched nor
    reported. Fills and returns ``report``; with ``dry_run`` nothing is written or
    deleted (CR-MDB-082 §S2.2)."""
    for key in ("written", "unchanged", "skipped", "unmanaged", "adopted", "removed"):
        report.setdefault(key, [])
    for rel, text in texts.items():
        agents.place_owned(root / rel, rel, text, force_managed, report,
                           classify=functools.partial(hooks.ownership_state, rel),
                           dry_run=dry_run)
    for command in sorted(_hook_command_set()):
        for rel in (f"{_HOOK_EXTENSIONS_DIR}/{command}.ts",
                    f"{_HOOK_INSTANCES_DIR}/{command}.toml"):
            path = root / rel
            if rel in texts or path.is_symlink() or not path.is_file():
                continue
            state = hooks.ownership_state(
                rel, path.read_bytes().decode("utf-8", errors="replace"))
            if state == agents.NOT_OWNED:
                continue
            if state == agents.OWNED_HAND_MODIFIED and not force_managed:
                report["skipped"].append(rel)
                continue
            if not dry_run:
                path.unlink()
            report["removed"].append(rel)
    return report


def _is_hook_file(rel: str) -> bool:
    """Whether ``rel`` is a top-level ``.pi/extensions/<c>.ts`` or
    ``hooks/instances/<c>.toml`` with ``<c>`` in :func:`_hook_command_set`: the hook files
    :func:`_place_hook_files` removes when the rendering no longer selects them."""
    return any(rel in (f"{_HOOK_EXTENSIONS_DIR}/{command}.ts",
                       f"{_HOOK_INSTANCES_DIR}/{command}.toml")
               for command in _hook_command_set())


def _hook_scripts_root(home: Path, verb: str = "init") -> Path:
    """Scripts root the compiled wiring points its commands at (§S5).

    Called ONCE, from :func:`run_init`'s validation phase — before the
    first write under ``--target`` and on ``--dry-run`` too (CR-MDB-033
    §S1) — so a failure init can know in advance never leaves a partial
    tree and is never previewed as a clean plan.

    Documented choice: commands target the DEPLOYED user-scope store
    (`<target-root>/.agents/hooks/scripts/…`, CR-MDB-015 §S6/PRD D10.7)
    — the one location the installer manifests the protocol scripts to —
    never a per-project copy (none exists) and never the repo checkout.
    The directory is read DIRECTLY from ``install.toml
    [install].hooks_scripts_dir``, the one place the installer records
    where it deployed the scripts (CR-MDB-033 §S1) — the scaffold never
    re-derives it. When that key is absent there is no fallback to
    ``Path.home()`` and no partial-key heuristic: :class:`ScaffoldError`
    is raised naming the missing key and ``modelb-axi --reinstall``, the
    run that records it. When no ``install.toml`` exists at ``home`` at
    all (the ``--harnesses`` dev-override path) a DISTINCT
    :class:`ScaffoldError` says so and names the installer as the
    remedy — no hook scripts have been deployed anywhere. The two cases
    are told apart by whether the file exists, never by which keys are
    present. Read-only — nothing is ever written there by the scaffold.
    ``verb`` names the calling verb in the messages (CR-MDB-082 §S1.3
    refusal 8: ``migrate``'s are ``init``'s with its own name)."""
    install_toml = home / INSTALL_TOML_NAME
    if not install_toml.is_file():
        raise ScaffoldError(
            f"no install.toml exists at {home}, so no hook scripts have "
            f"been deployed anywhere for {verb} to wire; run the installer "
            f"(`modelb-axi --modelb-home {home}`) first, then re-run {verb}"
        )
    configured = load_install_toml(home).get("install", {}).get(
        "hooks_scripts_dir"
    )
    if not configured:
        raise ScaffoldError(
            f"{home / 'install.toml'} does not record "
            f"[install].hooks_scripts_dir, so {verb} cannot tell where the "
            "hook scripts were deployed; run `modelb-axi --reinstall` to "
            f"record it, then re-run {verb}"
        )
    return Path(str(configured)).expanduser()


def _check_hook_scripts(scripts_root: Path, instances: list[dict],
                        verb: str = "init") -> None:
    """Every hook init would emit has its script as an executable file in
    the resolved store (CR-MDB-062 §S7).

    Called from :func:`run_init`'s validation phase, once
    :func:`_hook_scripts_root` resolves and before the first write — a
    wiring whose command names a missing or non-executable script would
    fail closed on every tool call. Raises ONE :class:`ScaffoldError`
    naming each unusable script and ``modelb-axi --reinstall``, the run
    that redeploys the store. Read-only. ``verb`` names the calling verb in
    the message (CR-MDB-082 §S1.3 refusal 8)."""
    unusable = []
    for instance in instances:
        command = instance["command"]
        script = scripts_root / command
        if not (script.is_file() and os.access(script, os.X_OK)):
            unusable.append(command)
    if unusable:
        raise ScaffoldError(
            f"the hook-script store {scripts_root} lacks an executable "
            f"script for {', '.join(unusable)}, which {verb} would wire; run "
            "`modelb-axi --reinstall` to redeploy the hook scripts, then "
            f"re-run {verb}"
        )


def _render_hooks_readme(
    report: dict, instances: list[dict], harnesses: list[str],
) -> str:
    """`hooks/README.md` = the human-readable §S4 compiler report (§S5):
    per-harness accounting — emitted files, wired hooks and notes —
    nothing silent. ``report`` carries an entry for every harness in
    ``harnesses``: :func:`run_init` validates the set against the roster
    and resolves the scripts root before emission (CR-MDB-031 C5 F8).
    The first line is the hooks' ownership marker (CR-MDB-082 §S3.1)."""
    lines = [
        "# hooks — compiler report",
        "",
        "Rendered by `modelb-axi init` and `modelb-axi migrate`: neutral-schema",
        "instances under `hooks/instances/*.toml`, compiled per installed",
        "harness. Re-render with `modelb-axi migrate` — never hand-edit the",
        "compiled wiring.",
        "",
        "## Neutral-schema instances (stack/mode-derived)",
        "",
    ]
    for instance in instances:
        lines.append(
            f"- `{instance['command']}` (event: {instance['event']})"
        )
    lines += ["", "## Per-harness accounting", ""]
    for harness in harnesses:
        entry = report[harness]
        lines.append(f"### {harness}")
        lines.append("")
        wired = [i["command"] for i in instances]
        if wired:
            lines.append(f"- wired hooks: {', '.join(wired)}")
        if entry["emitted_files"]:
            lines.append(
                f"- emitted files: {', '.join(entry['emitted_files'])}"
            )
        for note in entry["notes"]:
            lines.append(f"- {note}")
        lines.append("")
    return hooks.marked(_HOOKS_README, "\n".join(lines))


def _agent_sources(home: Path) -> tuple[Path, Path]:
    """Asset-root resolution for the agent templates + stack TOMLs
    (CR-MDB-025 §S6): ``install.toml [install].asset_root`` →
    :func:`default_asset_root`.
    Returns ``(templates_dir, stacks_dir)``."""
    candidates: list[Path] = []
    configured = load_install_toml(home).get("install", {}).get("asset_root")
    if configured:
        candidates.append(Path(str(configured)))
    candidates.append(default_asset_root())
    for root in candidates:
        templates = root / "generator" / "templates"
        stacks = root / "generator" / "stacks"
        if templates.is_dir() and stacks.is_dir():
            return templates, stacks
    raise ScaffoldError(
        "no generator/templates + generator/stacks found under any asset "
        "root; tried: " + ", ".join(str(c) for c in candidates)
    )


def _workflow_sources(home: Path) -> Path:
    """Asset-root resolution for the release-workflow templates and scripts
    (CR-MDB-068 §S2), the chain of :func:`_agent_sources`:
    ``install.toml [install].asset_root`` → :func:`default_asset_root`.
    Returns the ``workflows-src`` directory of the first root holding one."""
    candidates: list[Path] = []
    configured = load_install_toml(home).get("install", {}).get("asset_root")
    if configured:
        candidates.append(Path(str(configured)))
    candidates.append(default_asset_root())
    for root in candidates:
        source = root / "workflows-src"
        if source.is_dir():
            return source
    raise ScaffoldError(
        "no workflows-src/ found under any asset root; tried: "
        + ", ".join(str(c) for c in candidates)
    )


#: CR-MDB-068 §S5: the release setup task of each stack, keyed by stack; stacks sharing a
#: task (quarkus and java: the Maven wrapper) carry it once.
_RELEASE_STACK_TASKS: dict[str, str] = {
    "python": ("Add a `tests/` package holding the project's unittest modules — the "
               "release workflow's `test-python` job discovers its tests there"),
    "bun": ("Commit `bun.lock` — the release workflow's `test-bun` job installs from "
            "the frozen lockfile"),
    "rust": ("Commit `Cargo.lock` — the release workflow's `test-rust` job builds "
             "locked"),
    "quarkus": ("Commit the executable Maven wrapper `mvnw` — the release workflow's "
                "Maven test job runs it"),
    "java": ("Commit the executable Maven wrapper `mvnw` — the release workflow's "
             "Maven test job runs it"),
    "arduino": ("Add an executable `.github/scripts/ci-test` — the release workflow's "
                "`test-arduino` job runs it and fails naming it when it is missing; an optional "
                "executable `.github/scripts/ci-setup` runs first, outside the hermetic runner, "
                "for anything that needs the network; it names its stores through `$GITHUB_ENV` "
                "and `$GITHUB_PATH`"),
}
#: CR-MDB-068 §S5: the one task every rendered workflow needs (its `create-release` job).
_RELEASE_PAT_TASK = (
    "Add the `RELEASE_PAT` repository secret, a token with `contents: write` — the "
    "release workflow's `create-release` job creates the release with it, so the release "
    "fires the publish run"
)
#: CR-MDB-068 §S5: the release setup task of each target, keyed by target name.
_RELEASE_TARGET_TASKS: dict[str, str] = {
    "pypi": ("Create the `pypi` and `testpypi` environments in the repository settings, "
             "and add `release.yml` as a trusted publisher on PyPI (environment `pypi`) and "
             "on TestPyPI (environment `testpypi`)"),
    # CR-MDB-104 §S4.1: the npm order that works.
    "npm": ("Create the `npm` environment in the repository settings and add the "
            "`NPM_TOKEN` repository secret for the very first publish only; after it, revoke "
            "the token and delete the secret; then add the package's trusted publisher on npm "
            "(this repository, `release.yml`, environment `npm`) within the two days before "
            "the next release's publish, with \"publish directly with `npm publish`\" ticked "
            "(the job stays `npm publish`); finally set the package to require two-factor "
            "authentication and disallow tokens"),
    # CR-MDB-071 §S4: the header's crates and maven-central items, as tasks.
    "crates": ("Create the `crates` environment in the repository settings, admitting the "
               "version tags, and add the `CARGO_REGISTRY_TOKEN` repository secret for the "
               "first publish; then add the crates.io trusted publisher (this repository, "
               "`release.yml`, environment `crates`) and delete the token"),
    "maven-central": ("Create the `maven-central` environment in the repository settings, "
                      "admitting the version tags; verify the namespace on the Central Portal; "
                      "add the repository secrets `MAVEN_CENTRAL_USERNAME` and "
                      "`MAVEN_CENTRAL_PASSWORD` (a Portal user token), `MAVEN_GPG_PRIVATE_KEY` "
                      "and `MAVEN_GPG_PASSPHRASE`; make the POM carry "
                      "`central-publishing-maven-plugin` with `<extensions>true</extensions>`, "
                      "the sources and javadoc jars, and `maven-gpg-plugin` 3.2.0 or newer; "
                      "commit one `mvnw` at the repository root"),
    "github-assets": ("Add an executable `.github/scripts/build-assets` that fills "
                      "`dist-assets/` — the release workflow's rehearsal and its "
                      "`publish-github-assets` job run it"),
}


def release_setup_tasks(stacks: list[str], targets: list[str]) -> list[str]:
    """The release workflow's setup tasks (CR-MDB-068 §S5), each without its ``- [ ] ``
    prefix: one per stack (a task two stacks share, once), the ``RELEASE_PAT`` secret, then one
    per canonical target (``name`` or ``name:dir``) that publishes: an ``arduino`` source needs
    no setup (CR-MDB-084 §S6.3)."""
    tasks: list[str] = []
    for stack in stacks:
        task = _RELEASE_STACK_TASKS.get(stack)
        if task is not None and task not in tasks:
            tasks.append(task)
    tasks.append(_RELEASE_PAT_TASK)
    for target in targets:
        name = target.partition(":")[0]
        if name not in workflows._UNPUBLISHED:
            tasks.append(_RELEASE_TARGET_TASKS[name])
    return tasks


def _release_targets(value: str) -> list[str]:
    """The canonical ``RELEASE_TARGETS`` value as a list (empty for no target)."""
    return value.split(",") if value else []


def _place_release_files(root: Path, texts: dict[str, str], force_managed: bool,
                         report: dict, *, dry_run: bool = False) -> dict:
    """Write the pre-rendered release files under ``root`` by the ownership rules
    (``agents.place_owned`` classifying by :func:`workflows.ownership_state`, CR-MDB-068
    §S5/§S6); fills and returns ``report`` (``written`` / ``unchanged`` / ``skipped``
    / ``unmanaged``); with ``dry_run`` nothing is written (CR-MDB-082 §S2.2)."""
    for key in ("written", "unchanged", "skipped", "unmanaged"):
        report.setdefault(key, [])
    for rel, text in texts.items():
        agents.place_owned(root / rel, rel, text, force_managed, report,
                           classify=workflows.ownership_state, dry_run=dry_run)
    return report


def _managed_release_workflow(root: Path) -> bool:
    """Whether ``root`` holds a ``release.yml`` under the release-workflow marker, intact or
    hand-modified (CR-MDB-068 §S6)."""
    path = root / workflows.RELEASE_YML
    if not path.is_file():
        return False
    text = path.read_bytes().decode("utf-8", errors="replace")
    return workflows.ownership_state(text) != agents.NOT_OWNED


def _ownership_warnings(skipped: list[str], unmanaged: list[str],
                        stale: frozenset[str] = frozenset()) -> list[str]:
    """One warning per file the ownership rules left alone (CR-MDB-025 §S6): a hand-modified
    one names ``--force-managed``, which deletes it when it is in ``stale`` (a hook file the
    rendering no longer selects, CR-MDB-082 §S3.4) and overwrites it otherwise; an unmanaged
    one says no flag overwrites it."""
    return ([f"skipping hand-modified managed file {rel} (marker hash mismatch; re-run with "
             f"--force-managed to {'delete' if rel in stale else 'overwrite'})"
             for rel in skipped]
            + [f"unmanaged: {rel} — no Model B marker; left untouched (no flag "
               "overwrites it)" for rel in unmanaged])


def _renders_agents(harnesses: list[str]) -> bool:
    """True when any harness has a project agent directory + emitter."""
    return any(h in agents.PROJECT_AGENT_DIRS for h in harnesses)


def _prerender_agents(
    stacks: list[str], harnesses: list[str], agent_sources: tuple[Path, Path], tools: dict,
) -> dict[str, str]:
    """Every agent definition of the project, rendered in memory in the form
    the lean-ctx verdict selects (CR-MDB-045 §S8), with each harness's one
    ``general-purpose.md`` rendered under the recorded verdicts ``tools``
    (CR-MDB-103 §S2.2). A render failure — a missing or unreadable template
    or built-in passages file, a definition still naming lean-ctx — is a
    :class:`ScaffoldError`, raised before any write."""
    lean_ctx = tools.get("lean-ctx") == TOOL_PRESENT
    try:
        rendered = agents.render_definitions(
            stacks, harnesses, *agent_sources, lean_ctx=lean_ctx)
        for harness in harnesses:
            if harness in agents.PROJECT_AGENT_DIRS and harness in agents.EMITTERS:
                rendered[str(agents.general_purpose_relpath(harness))] = (
                    agents.render_general_purpose(
                        harness, agent_sources[0], lean_ctx=lean_ctx, tools=tools))
        return rendered
    except agents.AgentRenderError as exc:
        raise ScaffoldError(f"agent definitions cannot be rendered: {exc}") from exc


def _prerender_stack_skills(
    stacks: list[str], agent_sources: tuple[Path, Path],
) -> tuple[dict[str, str], dict[str, list[str]]]:
    """The project's stack skills (CR-MDB-085 §S1), from the ``generator/``
    directory of the asset root the agent sources resolved from: every file
    rendered in memory (keyed by project-relative path), and each stack's
    rendered skill names for the ``AGENTS.md`` stack line. A declaration or
    source that cannot be rendered is a :class:`ScaffoldError`, raised before
    any write."""
    generator_dir = agent_sources[0].parent
    try:
        texts = stack_skills.render_skills(generator_dir, stacks)
        declared = stack_skills.skills_for(
            stack_skills.load_declaration(generator_dir), stacks)
    except stack_skills.StackSkillError as exc:
        raise ScaffoldError(f"stack skills cannot be rendered: {exc}") from exc
    rendered = {rel.split("/")[2] for rel in texts}
    names = {stack: [n for n in found if n in rendered] for stack, found in declared.items()}
    return texts, names


def _prerender_project_bundles(
    stacks: list[str], agent_sources: tuple[Path, Path],
) -> tuple[dict[str, str], dict[str, list[str]]]:
    """The project's per-project bundles (CR-MDB-120 §S2), declared in the
    ``generator/`` directory of the asset root the agent sources resolved
    from and read from its ``skills-src/``: every file rendered in memory
    (keyed by project-relative path, beside the stack skills), and each
    stack's rendered bundle names for the ``AGENTS.md`` stack line. A
    declaration or source that cannot be rendered is a :class:`ScaffoldError`,
    raised before any write."""
    asset_root = agent_sources[0].parent.parent
    try:
        texts = project_bundles.render_bundles(asset_root, stacks)
        declaration = project_bundles.load_declaration(
            asset_root / project_bundles.GENERATOR_DIRNAME)
    except project_bundles.ProjectBundleError as exc:
        raise ScaffoldError(f"per-project bundles cannot be rendered: {exc}") from exc
    rendered = {rel.split("/")[2] for rel in texts}
    names = {
        stack: [n for n in project_bundles.bundles_for(declaration, [stack]) if n in rendered]
        for stack in stacks
    }
    return texts, names


def _git(target: Path, *args: str) -> None:
    """Run git under ``target`` with explicit identity config so commits
    work in bare CI environments (§S4)."""
    cmd = [
        "git", "-C", str(target),
        "-c", "user.email=modelb-axi@localhost",
        "-c", "user.name=modelb-axi",
        "-c", "commit.gpgsign=false",
        *args,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise ScaffoldError(
            f"git {' '.join(args)} failed under {target}: "
            f"{proc.stderr.strip() or proc.stdout.strip()}"
        )


def _git_flow_init(target: Path) -> None:
    """Run ``git flow init -d`` in ``target`` (CR-MDB-100 §S5.2); a failure
    raises :class:`ScaffoldError` naming the command and its remedy."""
    command = "`git " + " ".join(_GIT_FLOW_INIT) + "`"
    try:
        _git(target, *_GIT_FLOW_INIT)
    except ScaffoldError as exc:
        raise ScaffoldError(
            f"{command} failed in {target} ({exc}); the scaffold commit stays — "
            f"run {command} in {target} to initialise git flow"
        ) from exc


def _emit_plan(
    target: Path,
    *,
    name: str,
    token: str,
    acronym: str,
    mode: str,
    owner: str,
    stacks: list[str],
    harnesses: list[str],
    sub_projects: list[str],
    no_commit: bool,
    home: Path,
    hook_scripts_root: Path | None,
    emitted: list[str] | None = None,
    agent_sources: tuple[Path, Path] | None = None,
    agent_texts: dict[str, str] | None = None,
    force_managed: bool = False,
    ownership: dict | None = None,
    schema: list[dict],
    registry: dict,
    tools: dict | None = None,
    tool_states: dict | None = None,
    release_texts: dict[str, str] | None = None,
    release_setup: list[str] | None = None,
    skill_texts: dict[str, str] | None = None,
    skill_names: dict[str, list[str]] | None = None,
    bundle_names: dict[str, list[str]] | None = None,
    tracked_renders: tuple[str, ...] | list[str] = (),
    crucible_toml_text: str | None = CRUCIBLE_TOML_TEXT,
    declaration_texts: dict[str, str] | None = None,
    register_argv: list[str] | None = None,
    registration: dict | None = None,
    existing_repository: bool = False,
) -> list[str]:
    """Perform the real §S3/§S4 emission under ``target``; returns the
    emitted file paths (relative to ``target``). Of them, the initial
    commit carries all but those the ``.gitignore`` ignores; its managed
    block leaves out the opted-out paths ``tracked_renders`` (CR-MDB-094
    §S1.4/§S3).

    ``hook_scripts_root`` is resolved by :func:`run_init` during
    validation (CR-MDB-033 §S1) — ``None`` only when no roster harness
    needs compiled wiring; emission never resolves it itself.

    ``emitted`` is an optional caller-owned out-list, appended to only
    AFTER each write succeeds, so the caller still holds exactly the
    files written when emission raises (CR-MDB-033 §S4). It is passed
    through to :func:`compile_wiring` as its ``emitted`` out-list, so
    compiled wiring files are recorded per write (not after the compiler
    returns) and each appears exactly once.

    ``agent_sources`` is the ``(templates_dir, stacks_dir)`` pair resolved
    by :func:`run_init` during validation (CR-MDB-025 §S6); ``None``
    renders no agent definitions. ``agent_texts`` is every definition
    :func:`run_init` rendered in memory during validation (CR-MDB-045
    §S8); emission writes only that text.

    ``ownership``, when given, receives the permission policy's
    ``skipped`` (hand-edited) and ``unmanaged`` paths (CR-MDB-037 §S3).

    ``schema``/``registry`` are the project-settings schema and the values
    :func:`run_init` resolved from it in validation (CR-MDB-043 §S2).

    ``tools``/``tool_states`` are the installation's recorded verdicts
    (:func:`read_tool_verdicts`, :func:`_tool_key_states`): they shape the
    capability contract and the setup tasks, and the agents take the
    lean-ctx form only when lean-ctx is present (CR-MDB-045 §S5/§S8).

    ``release_texts`` is the release workflow and its two scripts
    :func:`run_init` rendered in validation, written at the root under the
    ownership rules; ``release_setup`` their setup tasks, carried by the
    root ``AGENTS.md``'s Setup section (CR-MDB-068 §S5).

    ``skill_texts`` is the stack skills :func:`run_init` rendered in
    validation, written at the root under the ownership rules; ``skill_names``
    each stack's skills, named by the ``AGENTS.md`` stack line (CR-MDB-085
    §S1.3/§S1.5). ``skill_texts`` carries the per-project bundles too, placed
    by the same rules and committed with the rest; ``bundle_names`` each
    stack's bundles, named beside its skills (CR-MDB-120 §S2.1/§S2.3/§S2.4).

    ``crucible_toml_text`` is the ``crucible.toml`` :func:`run_init` rendered in validation
    (``None`` leaves an existing file that does not parse as it is), and ``declaration_texts``
    the test declaration's other files, keyed by project-relative path (CR-MDB-099 §S4.1).

    ``register_argv``, when given, is the ``project-create`` call :func:`run_init` built in
    validation: it runs after every file is written and before the initial commit, and
    ``AGENTS.md`` is rendered again for its outcome, which the caller-owned ``registration``
    receives (:func:`_register_project`; CR-MDB-106 §S1.1/§S2.4).

    ``existing_repository`` is whether ``target`` held a git repository before the run
    (:func:`run_init` tells it in validation): ``init`` then runs no git command, so it
    commits nothing and never moves ``HEAD`` (CR-MDB-123 §S2.5, R2)."""
    if emitted is None:
        emitted = []
    tools = tools or {}
    knowledge_category = registry["KNOWLEDGE_CATEGORY"]

    def write(rel: str, text: str) -> None:
        path = target / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(path, text.encode("utf-8"))
        emitted.append(rel)

    def write_envrc(rel: str) -> None:
        """CR-MDB-047 \u00a7S2: ``.envrc`` (exactly :data:`ENVRC_TEXT`) beside a
        ``.env``, so direnv loads it. One already reading so is left as it
        is; one with other content is the user's \u2014 left alone and reported
        as unmanaged, under the ownership rules."""
        path = target / rel
        if path.is_file() or path.is_symlink():
            if path.is_file() and path.read_text(encoding="utf-8") == ENVRC_TEXT:
                return
            if ownership is not None:
                ownership.setdefault("unmanaged", []).append(rel)
            return
        write(rel, ENVRC_TEXT)

    def write_changelog() -> None:
        """CR-MDB-058 §S5: the root ``CHANGELOG.md`` skeleton
        (:data:`CHANGELOG_TEXT`). One already byte-identical to it is left as
        it is, reported nowhere, as an identical ``.envrc`` is; any other
        existing one is the project's own — left byte for byte and reported
        as unmanaged, as ``.envrc`` is."""
        path = target / CHANGELOG_NAME
        if path.exists() or path.is_symlink():
            if path.is_file() and path.read_bytes() == CHANGELOG_TEXT.encode("utf-8"):
                return
            if ownership is not None:
                ownership.setdefault("unmanaged", []).append(CHANGELOG_NAME)
            return
        write(CHANGELOG_NAME, CHANGELOG_TEXT)

    target.mkdir(parents=True, exist_ok=True)

    # §S3.1 registry + §S3.5 .gitignore.
    write(".env", _render_env(schema, registry, firmware_dir=_firmware_dir_value(target),
                              maven_dir=_maven_dir_value(target),
                              project_key=_project_key_value(target)))
    write_envrc(".envrc")
    write(".env.local", _render_env_local(schema, registry))
    # CR-MDB-094 §S1.4: an existing .gitignore is kept, init's own lines it
    # lacks appended, then the managed block (validated in run_init).
    gitignore_path = target / ".gitignore"
    existing_gitignore = (_read_gitignore(gitignore_path)
                          if gitignore_path.is_file() else None)
    write(".gitignore", _render_gitignore(tracked_renders, existing_gitignore))
    # CR-MDB-057 §S2: one crucible.toml, at the root only — a monorepo
    # sub-project gets none (the client resolves to the repository root).
    # CR-MDB-099 §S4.1: an existing one keeps its tables; the test declaration with it.
    if crucible_toml_text is not None:
        write(CRUCIBLE_TOML_NAME, crucible_toml_text)
    for rel, text in (declaration_texts or {}).items():
        write(rel, text)
    # CR-MDB-058 §S5: one CHANGELOG.md, at the root only — a sub-project
    # gets none.
    write_changelog()

    # §S3.2 docs model; CR-MDB-048 §S2: no queue README — the Crucible
    # board holds the queue, docs/changes/ the specs.
    write("docs/changes/.gitkeep", "")
    write("docs/research/.gitkeep", "")

    # §S3.3 AGENTS.md (Pi reads it natively — no anchor file).
    def agents_md(key_done: bool = False, meta_done: bool = False) -> str:
        return _render_agents_md(name, token, acronym, mode, owner, stacks, harnesses,
                                 knowledge_category, registry.get("SANDESH_PROJECT"),
                                 tool_states, tools, release_setup,
                                 stack_skill_names=skill_names, bundle_names=bundle_names,
                                 no_commit=no_commit or existing_repository,
                                 key_done=key_done,
                                 meta_done=meta_done,
                                 production_branch=registry.get(PRODUCTION_BRANCH_KEY)
                                 or workflows.DEFAULT_PRODUCTION_BRANCH)

    # CR-MDB-106 §S2.3: a key the root .env carries is registered; its task is done.
    write("AGENTS.md", agents_md(bool(_project_key_value(target))))

    # §S3.7 hooks seam — filled by CR-MDB-015 §S5: stack/mode-derived
    # neutral-schema instances + compiled wiring for the installed harness
    # set + the compiler report as hooks/README.md.
    instances = _hook_instances(stacks, mode)
    for instance in instances:
        write(
            f"hooks/instances/{instance['command']}.toml",
            _render_instance_toml(instance),
        )
    roster_harnesses = [h for h in harnesses if h in HARNESS_ROSTER_IDS]
    report: dict = {}
    if roster_harnesses and hook_scripts_root is not None:
        report = compile_wiring(
            instances, roster_harnesses, target, hook_scripts_root,
            emitted=emitted,
        )
    write("hooks/README.md", _render_hooks_readme(report, instances, harnesses))

    # CR-MDB-025 §S6: the project's agent definitions, per installed
    # harness with an emitter; a stack with no stack TOML renders none.
    if agent_sources is not None:
        agent_report: dict = {}
        try:
            agents.render_project(
                target, stacks, harnesses, *agent_sources, report=agent_report,
                lean_ctx=tools.get("lean-ctx") == TOOL_PRESENT, rendered=agent_texts,
            )
        finally:
            emitted.extend(agent_report.get("written", []))

    # CR-MDB-085 §S1.3: the stack skills, at the root only, under the
    # agent definitions' ownership rules.
    if skill_texts:
        skill_report: dict = {}
        try:
            stack_skills.place_skills(target, skill_texts, force_managed, skill_report)
        finally:
            emitted.extend(skill_report.get("written", []))
            if ownership is not None:
                for key in ("skipped", "unmanaged"):
                    ownership.setdefault(key, []).extend(skill_report.get(key, []))

    # CR-MDB-037 §S3: the workflow permission policy, for a Pi project,
    # under the CR-MDB-025 §S6 ownership rules.
    if "pi" in harnesses:
        policy_report: dict = {}
        try:
            permission_policy.place_project_policy(
                target, force_managed=force_managed, report=policy_report,
                lean_ctx=tools.get("lean-ctx") == TOOL_PRESENT,
            )
            # CR-MDB-121 §S2: beside the policy, the owned extension that
            # removes Pi's `bash`, in a lean-ctx project only.
            permission_policy.place_no_bash_extension(
                target, force_managed=force_managed, report=policy_report,
                lean_ctx=tools.get("lean-ctx") == TOOL_PRESENT,
            )
        finally:
            emitted.extend(policy_report.get("written", []))
            if ownership is not None:
                for key in ("skipped", "unmanaged"):
                    ownership.setdefault(key, []).extend(policy_report.get(key, []))

    # CR-MDB-091 §S2: the project's lean-ctx config, at the root, whatever the
    # harnesses and the recorded lean-ctx verdict (PRD D5), under the same
    # ownership rules.
    config_report: dict = {}
    try:
        lean_ctx_config.place_project_config(
            target, force_managed=force_managed, report=config_report,
        )
    finally:
        emitted.extend(config_report.get("written", []))
        if ownership is not None:
            for key in ("skipped", "unmanaged"):
                ownership.setdefault(key, []).extend(config_report.get(key, []))

    # CR-MDB-068 §S5: the release workflow and its two scripts, at the root
    # only, under the same ownership rules.
    if release_texts is not None:
        release_report: dict = {}
        try:
            _place_release_files(target, release_texts, force_managed, release_report)
        finally:
            emitted.extend(release_report.get("written", []))
            if ownership is not None:
                for key in ("skipped", "unmanaged"):
                    ownership.setdefault(key, []).extend(release_report.get(key, []))

    # §S3 monorepo: per-sub-project registry + override.
    for sub in sub_projects:
        write(f"{sub}/.env", _render_env(schema, registry, sub=True,
                                          firmware_dir=_firmware_dir_value(target / sub),
                                          maven_dir=_maven_dir_value(target / sub),
                                          project_key=_project_key_value(target / sub)))
        write_envrc(f"{sub}/.envrc")
        write(f"{sub}/AGENTS.md",
              _render_sub_agents_md(name, sub, token, acronym, knowledge_category))

    # CR-MDB-106 §S1.1/§S2.4: the registration, after every file and before the
    # initial commit; AGENTS.md is rendered again for its outcome (listed once).
    if register_argv is not None:
        outcome = _register_project(register_argv, target)
        if outcome["key_done"]:
            atomic_write(target / "AGENTS.md",
                         agents_md(True, outcome["registered"]).encode("utf-8"))
        if registration is not None:
            registration.update(outcome)

    # CR-MDB-123 §S2.5 (R2): a repository init did not create gets no commit, and its
    # HEAD stays where it is; the envelope gives the commands that commit on develop.
    if existing_repository:
        return emitted
    # §S3.5 git + §S4 one-commit policy.
    _git(target, "init", "-b", "master")
    if no_commit:
        # §S4: zero commits AND nothing staged — leave HEAD on an unborn
        # develop so a later hand-commit still lands per git-flow.
        _git(target, "symbolic-ref", "HEAD", "refs/heads/develop")
    else:
        # §S4: everything init wrote but the ignored files — the emitted
        # .gitignore's `.env.local` pattern and managed block keep the overlay
        # and the machine-specific renders out of the commit (CR-MDB-094 §S1.4).
        _git(target, "add", "-A")
        _git(target, "commit", "-m", f"chore: scaffold {name} via modelb-axi init")
        _git(target, "checkout", "-b", "develop")
        # CR-MDB-100 §S5.2: git flow, recorded present, is initialised on
        # the new repository; its defaults match (`master`, `develop`).
        if _runs_git_flow_init(tools, no_commit):
            _git_flow_init(target)
    return emitted


#: The ``.env`` keys ``init`` carries over into the registry it writes (CR-MDB-106 §S2.3,
#: CR-MDB-110 §S1.1, CR-MDB-111 §S1.1): a ``.env`` holding only these is no collision
#: (CR-MDB-123 §S2.1/§S2.2).
_CARRIED_ENV_KEYS = frozenset({PROJECT_KEY_KEY, test_declaration.ARDUINO_DIR_VARIABLE,
                               test_declaration.MAVEN_DIR_VARIABLE})


def _env_holds_only_carried_keys(path: Path) -> bool:
    """Whether the registry file ``path`` names no key but :data:`_CARRIED_ENV_KEYS`; a file
    that cannot be read as UTF-8 is not (CR-MDB-123 §S2.1)."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return False
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        name = stripped.partition("=")[0].strip()
        if name.startswith("export "):
            name = name[len("export "):].strip()
        if name not in _CARRIED_ENV_KEYS:
            return False
    return True


def _hook_file_unowned(path: Path, rel: str) -> bool:
    """Whether the existing hook file ``rel`` carries no Model B marker (nor a legacy
    header), so ``init``'s write would replace a file it does not own (CR-MDB-123 §S2.1)."""
    if not path.is_file():
        return True
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return True
    return hooks.ownership_state(rel, text) == agents.NOT_OWNED


def _init_collisions(target: Path, stacks: list[str], mode: str,
                     sub_projects: list[str], *, pi_wired: bool = True) -> list[str]:
    """Every file under ``target`` that ``init`` would overwrite without an ownership check
    (CR-MDB-123 §S2.1, R1): ``AGENTS.md``, ``.env.local``, an unmarked hook file (each hook's
    Pi wiring ``.pi/extensions/<command>.ts`` too, when ``pi_wired``), and a
    ``.env`` holding a key ``init`` does not carry over; each sub-project's ``AGENTS.md``
    and ``.env`` likewise. The files ``init`` keeps or places under the ownership rules
    (§S2.2) are never named. Relative paths, in the order ``init`` writes them."""
    def present(rel: str) -> bool:
        path = target / rel
        return path.exists() or path.is_symlink()

    collisions: list[str] = []
    if present(".env") and not _env_holds_only_carried_keys(target / ".env"):
        collisions.append(".env")
    for rel in (".env.local", "AGENTS.md"):
        if present(rel):
            collisions.append(rel)
    instances = _hook_instances(stacks, mode)
    hook_rels = [f"{_HOOK_INSTANCES_DIR}/{instance['command']}.toml" for instance in instances]
    if pi_wired:
        hook_rels += [f".pi/extensions/{instance['command']}.ts" for instance in instances]
    hook_rels.append("hooks/README.md")
    for rel in hook_rels:
        if present(rel) and _hook_file_unowned(target / rel, rel):
            collisions.append(rel)
    for sub in sub_projects:
        env_rel = f"{sub}/.env"
        if present(env_rel) and not _env_holds_only_carried_keys(target / env_rel):
            collisions.append(env_rel)
        if present(f"{sub}/AGENTS.md"):
            collisions.append(f"{sub}/AGENTS.md")
    return collisions


def _collision_refusal(target: Path, collisions: list[str]) -> str:
    """The refusal naming every file ``init`` would overwrite (CR-MDB-123 §S2.1/§S2.3): a
    governed project (its root ``.env`` records ``PROJECT_STACKS``, the test ``migrate``
    uses) is pointed to ``modelb-axi migrate``; any other is told to move the files aside."""
    named = ", ".join(collisions)
    head = (f"init would overwrite {len(collisions)} existing file(s) in {target}: {named}")
    env_path = target / ".env"
    governed = False
    if env_path.is_file():
        try:
            governed = bool(_read_env_value(env_path, PROJECT_STACKS_KEY))
        except (OSError, UnicodeDecodeError):
            governed = False
    if governed:
        return (f"{head}; its .env records {PROJECT_STACKS_KEY}, so Model B already governs "
                "this project: run `modelb-axi migrate` from its root instead of init")
    return (f"{head}; init does not take over an existing project: move these files aside "
            "and run init again")


def _existing_repository_fields(name: str) -> dict:
    """The envelope fields of an ``init`` into a repository it did not create
    (CR-MDB-123 §S2.5, R2): no commit made, ``HEAD`` unmoved, and the commands that commit
    the scaffold on a new ``develop`` branch."""
    return {
        "commit": ("no commit made: the target was already a git repository, so init "
                   "committed nothing and left HEAD where it was; run commit_commands to "
                   "commit the scaffold on a new develop branch"),
        "commit_commands": [
            # `-B`: also takes the develop that AGENTS.md's `git flow init -d` makes.
            "git checkout -B develop",
            "git add -A",
            f'git commit -m "chore: scaffold {name} via modelb-axi init"',
        ],
    }


def run_init(args: argparse.Namespace, home: Path) -> int:
    """Entry for the ``init`` subcommand. Returns the process exit code."""
    dry_run = bool(getattr(args, "dry_run", False))
    print("modelb-axi: init — scaffold flow", file=sys.stderr)
    register = bool(getattr(args, "register", False))
    try:
        harnesses, harness_source = resolve_harnesses(
            home, getattr(args, "harnesses", None),
        )
        schema = load_schema(PROJECT_SCHEMA_PATH)
        missing = [
            flag for dest, flag in _required_flags(schema)
            if not getattr(args, dest, None)
        ]
        if missing:
            raise ScaffoldError(
                f"missing required value(s): {', '.join(missing)} "
                "(every setup query has a flag; supply them for a "
                "non-interactive run)"
            )
        stacks = parse_stacks(args.stacks)
        sub_projects = _sub_projects(args.repo_shape)
        # CR-MDB-115 §S1: the visibility is settled into the --visibility dest before
        # resolve_registry, so its validate rule always sees a value.
        visibility, visibility_warning = _settle_visibility(
            Path(args.target).expanduser(), getattr(args, "visibility", None))
        if visibility["source"] == "flag":
            # A given flag passes the rule here: the registry skips an empty optional value.
            try:
                _check_visibility(visibility["value"])
            except ValueError as exc:
                raise ScaffoldError(f"{PROJECT_VISIBILITY_KEY} (--visibility): value "
                                    f"{visibility['value']!r} {exc}") from exc
        args.visibility = visibility["value"]
        # CR-MDB-094 §S3.1/§S1.3: the opt-out and any .gitignore already in
        # the target are validated before the first write.
        tracked_renders = parse_tracked_renders(getattr(args, "tracked_renders", None) or "")
        gitignore_warnings: list[str] = []
        if getattr(args, "target", None):
            existing = Path(args.target).expanduser() / ".gitignore"
            if existing.is_file():
                existing_text = _read_gitignore(existing)
                _with_gitignore_block(existing_text, tracked_renders, str(existing))
                # CR-MDB-139 item 3: an opt-out the project's own lines undo.
                gitignore_warnings = _undone_opt_out_warnings(
                    existing_text, tracked_renders, str(existing))
        # CR-MDB-045 §S2: the installation's recorded verdicts, read from
        # install.toml before any project value is rendered — never probed.
        install = load_install_toml(home)
        tools, unrecorded = read_tool_verdicts(install, stacks)
        tool_states = _tool_key_states(install, stacks)
        not_applied = _overrides_not_applied(schema, tools, vars(args))
        schema = _active_schema(schema, tools)
        # CR-MDB-043 §S2: derive + validate every registry value BEFORE
        # any write (and before --dry-run reports them).
        registry = resolve_registry(schema, vars(args))
        # CR-MDB-106 §S1.2: values project-create cannot take are refused here.
        if register:
            _check_register_values(registry)
    except (ScaffoldError, UnknownHarnessError) as exc:
        print(f"modelb-axi: error: {exc}", file=sys.stderr)
        print(envelope("init", False, warnings=[str(exc)], dry_run=dry_run))
        return 2

    target = Path(args.target).expanduser()
    # CR-MDB-123 §S2.1/§S2.4: a file init would overwrite is refused before the first
    # write, the dry run alike, naming every such file.
    collisions = _init_collisions(target, stacks, args.mode, sub_projects,
                                  pi_wired=any(h in HARNESS_ROSTER_IDS for h in harnesses))
    if collisions:
        message = _collision_refusal(target, collisions)
        print(f"modelb-axi: error: {message}", file=sys.stderr)
        print(envelope("init", False, warnings=[message], dry_run=dry_run))
        return 2
    # CR-MDB-123 §S2.5 (R2): a repository init did not create is told before any write.
    existing_repository = (target / ".git").exists()
    plan = plan_files(sub_projects)
    print(f"  harnesses ({harness_source}): {', '.join(harnesses)}", file=sys.stderr)
    print(f"  visibility ({visibility['source']}): {visibility['value']}", file=sys.stderr)
    print(f"  plan: {len(plan)} files under {target}", file=sys.stderr)
    if unrecorded:
        print(
            f"  note: {INSTALL_TOML_NAME} records no verdict for {', '.join(unrecorded)} "
            "— treated as unknown and not set up; re-run the installer (modelb-axi) "
            "to record them",
            file=sys.stderr,
        )
    for note in not_applied:
        print(f"  note: {note}", file=sys.stderr)

    # CR-MDB-033 §S1: the hook-scripts dir is resolved here, in
    # validation, BEFORE the first write — a failure init can know in
    # advance never leaves a partial tree. --dry-run runs the same check
    # and carries the error text as a warning, so an unemittable plan is
    # never previewed as clean.
    plan_warnings: list[str] = []
    for warning in gitignore_warnings:
        print(f"modelb-axi: warning: {warning}", file=sys.stderr)
        plan_warnings.append(warning)
    if visibility_warning:
        print(f"modelb-axi: warning: {visibility_warning}", file=sys.stderr)
        plan_warnings.append(visibility_warning)
    hook_scripts_root: Path | None = None
    if any(h in HARNESS_ROSTER_IDS for h in harnesses):
        try:
            hook_scripts_root = _hook_scripts_root(home)
            # CR-MDB-062 §S7: once the store resolves, every emitted hook's
            # script must be an executable file there — same refuse-or-warn
            # rule; an unresolved store keeps today's error alone.
            _check_hook_scripts(hook_scripts_root, _hook_instances(stacks, args.mode))
        except ScaffoldError as exc:
            if not dry_run:
                print(f"modelb-axi: error: {exc}", file=sys.stderr)
                print(envelope("init", False, warnings=[str(exc)], dry_run=False))
                return 2
            print(f"modelb-axi: warning: {exc}", file=sys.stderr)
            plan_warnings.append(str(exc))

    # CR-MDB-025 §S6: the agent templates + stack TOMLs are resolved in
    # validation too, under the same dry-run/abort rule as above.
    agent_sources: tuple[Path, Path] | None = None
    if _renders_agents(harnesses):
        try:
            agent_sources = _agent_sources(home)
        except ScaffoldError as exc:
            if not dry_run:
                print(f"modelb-axi: error: {exc}", file=sys.stderr)
                print(envelope("init", False, warnings=[str(exc)], dry_run=False))
                return 2
            print(f"modelb-axi: warning: {exc}", file=sys.stderr)
            plan_warnings.append(str(exc))

    # CR-MDB-045 §S8: every agent is rendered in memory now, in the form
    # the lean-ctx verdict selects — a render failure is refused before the
    # first write, --dry-run included; emission writes only this text.
    agent_texts: dict[str, str] | None = None
    skill_texts: dict[str, str] | None = None
    skill_names: dict[str, list[str]] | None = None
    bundle_names: dict[str, list[str]] | None = None
    if agent_sources is not None:
        try:
            agent_texts = _prerender_agents(stacks, harnesses, agent_sources, tools)
            # CR-MDB-085 §S1.3: the stack skills too, before the first write.
            skill_texts, skill_names = _prerender_stack_skills(stacks, agent_sources)
            # CR-MDB-120 §S2.1: and the per-project bundles, placed with them.
            bundle_texts, bundle_names = _prerender_project_bundles(stacks, agent_sources)
            skill_texts = {**skill_texts, **bundle_texts}
        except ScaffoldError as exc:
            print(f"modelb-axi: error: {exc}", file=sys.stderr)
            print(envelope("init", False, warnings=[str(exc)], dry_run=dry_run))
            return 2

    # CR-MDB-068 §S5: the release workflow and its two scripts are rendered
    # in memory now — a render failure is refused before the first write,
    # --dry-run included; emission writes only this text.
    release_targets = _release_targets(registry.get(RELEASE_TARGETS_KEY, ""))
    try:
        # CR-MDB-115 §S2: rendered by the settled visibility.
        release_texts = workflows.render(stacks, release_targets, _workflow_sources(home),
                                         visibility=registry.get(PROJECT_VISIBILITY_KEY)
                                         or _DEFAULT_VISIBILITY,
                                         production_branch=registry.get(PRODUCTION_BRANCH_KEY)
                                         or workflows.DEFAULT_PRODUCTION_BRANCH)
    except (ScaffoldError, OSError, ValueError) as exc:
        message = f"the release workflow cannot be rendered: {exc}"
        print(f"modelb-axi: error: {message}", file=sys.stderr)
        print(envelope("init", False, warnings=[message], dry_run=dry_run))
        return 2
    release_setup = release_setup_tasks(stacks, release_targets)

    # CR-MDB-099 §S4.1/§S4.4: crucible.toml and the test declaration are
    # read, detected, validated and rendered now, before the first write;
    # an existing crucible.toml keeps its tables (never overwritten).
    crucible_toml_text, declared = _init_declaration(target, stacks, sub_projects, args.token)
    plan_warnings.extend(declared["warnings"])
    for warning in declared["warnings"]:
        print(f"modelb-axi: warning: {warning}", file=sys.stderr)

    register_argv, register_fields = _plan_registration(
        register, stacks, target, schema, registry, dry_run, plan_warnings)
    outcome: dict = {}
    key_present = False

    emitted: list[str] = []
    ownership: dict = {"skipped": [], "unmanaged": []}
    if not dry_run:
        try:
            _emit_plan(
                target,
                name=args.name,
                token=args.token,
                acronym=args.acronym,
                mode=args.mode,
                owner=args.owner,
                stacks=stacks,
                harnesses=harnesses,
                sub_projects=sub_projects,
                no_commit=bool(getattr(args, "no_commit", False)),
                home=home,
                hook_scripts_root=hook_scripts_root,
                emitted=emitted,
                agent_sources=agent_sources,
                agent_texts=agent_texts,
                force_managed=bool(getattr(args, "force_managed", False)),
                ownership=ownership,
                schema=schema,
                registry=registry,
                tools=tools,
                tool_states=tool_states,
                release_texts=release_texts,
                release_setup=release_setup,
                skill_texts=skill_texts,
                skill_names=skill_names,
                bundle_names=bundle_names,
                tracked_renders=tracked_renders,
                crucible_toml_text=crucible_toml_text,
                declaration_texts=declared["texts"],
                register_argv=register_argv,
                registration=outcome,
                existing_repository=existing_repository,
            )
        except (ScaffoldError, OSError) as exc:
            # CR-MDB-033 §S4: a mid-emission failure may leave a partial
            # tree; `emitted` lists exactly the files written before it.
            print(f"modelb-axi: error: {exc}", file=sys.stderr)
            print(envelope(
                "init", False, warnings=[str(exc)], dry_run=False,
                emitted=emitted,
            ))
            return 3
        key_present, register_fields = _report_registration(outcome, target, plan_warnings)

    # CR-MDB-037 §S3: a policy left alone under the ownership rules is
    # reported, in the wording `agents` uses for its own files.
    for warning in _ownership_warnings(ownership["skipped"], ownership["unmanaged"]):
        print(f"modelb-axi: warning: {warning}", file=sys.stderr)
        plan_warnings.append(warning)

    # CR-MDB-095 §S2.5: with Pi among the harnesses, the trust step runs
    # after emission (the target exists), dry run included (`planned`).
    trust_fields: dict = {}
    if "pi" in harnesses:
        trust_fields = _trust_step(
            target, force_managed=bool(getattr(args, "force_managed", False)),
            dry_run=dry_run, warnings=plan_warnings,
        )

    # CR-MDB-043 §S2: a captured key init leaves empty (the Crucible
    # project key) is reported, dry run or not — it is a setup step, not
    # a warning.
    setup_required = _setup_required(schema, registry)
    if key_present:
        # CR-MDB-106 §S2: the key row follows .env after the writes and the call.
        setup_required = [row for row in setup_required if row["key"] != PROJECT_KEY_KEY]
    for row in setup_required:
        print(f"  setup required: {row['key']} in {row['file']} is {row['note']}",
              file=sys.stderr)

    print(
        envelope(
            "init", True,
            warnings=plan_warnings,
            dry_run=dry_run,
            emitted=emitted,
            name=args.name,
            token=args.token,
            acronym=args.acronym,
            mode=args.mode,
            repo_shape=args.repo_shape,
            owner=args.owner,
            target=str(target),
            stacks=stacks,
            harnesses=harnesses,
            harness_source=harness_source,
            no_commit=bool(getattr(args, "no_commit", False)),
            register=register,
            planned=plan,
            registry=registry,
            tools=tools,
            setup_required=setup_required,
            release_setup=release_setup,
            skipped=ownership["skipped"],
            unmanaged=ownership["unmanaged"],
            **trust_fields,
            **declared["fields"],
            **register_fields,
            **(_existing_repository_fields(args.name) if existing_repository else {}),
        )
    )
    return 0


#: The stacks whose test declaration the step writes (CR-MDB-099 §S1.8, CR-MDB-110 §S3,
#: CR-MDB-111 §S2, CR-MDB-112 §S3).
DECLARED_STACKS = ("bun", "rust", "arduino", "java", "quarkus", "python")


def _firmware_dir_value(root: Path) -> str | None:
    """The root ``.env``'s ``ARDUINO_CRUCIBLE_PROJECT_DIR`` value, ``None`` when the file or
    the key is absent or the file cannot be read as UTF-8 (CR-MDB-110 §S1.1)."""
    env_path = root / ".env"
    if not env_path.is_file():
        return None
    try:
        return _read_env_value(env_path, test_declaration.ARDUINO_DIR_VARIABLE)
    except (OSError, UnicodeDecodeError):
        return None


def _maven_dir_value(root: Path) -> str | None:
    """The root ``.env``'s ``CRUCIBLE_MAVEN_DIR`` value exactly as written, double quotes kept
    so that a quoted value is refused; ``None`` when the file or the key is absent or the file
    cannot be read as UTF-8 (CR-MDB-111 §S1.1)."""
    env_path = root / ".env"
    if not env_path.is_file():
        return None
    try:
        return _read_env_value(env_path, test_declaration.MAVEN_DIR_VARIABLE, keep_quotes=True,
                               last=True)
    except (OSError, UnicodeDecodeError):
        return None


def _project_key_value(root: Path) -> str | None:
    """The root ``.env``'s ``CRUCIBLE_PROJECT_KEY`` value, ``None`` when the file or the key
    is absent or the file cannot be read as UTF-8 (CR-MDB-106 §S2.3)."""
    env_path = root / ".env"
    if not env_path.is_file():
        return None
    try:
        return _read_env_value(env_path, PROJECT_KEY_KEY)
    except (OSError, UnicodeDecodeError):
        return None


#: The bound, in seconds, on ``init --register``'s ``project-create`` call, read at call time
#: (CR-MDB-106 §S1.4).
PROJECT_CREATE_TIMEOUT = 60

#: The token and acronym ``project-create`` takes — the client's own rules, checked under
#: ``--register`` before the first write (CR-MDB-106 §S1.2).
_REGISTER_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9-]*")
_REGISTER_ACRONYM_RE = re.compile(r"[A-Z][A-Z0-9]*")

#: The registry keys never passed to ``project-create`` as a ``--set``: the key it writes,
#: the installed version, and the two it takes as flags (CR-MDB-106 §S1.4).
_REGISTER_LEFT_OUT = (PROJECT_KEY_KEY, "MODELB_VERSION", "PROJECT_TOKEN", "PROJECT_ACRONYM")

#: The ``envWritten`` values of a registered project (CR-MDB-106 §S2.1).
_REGISTERED_ENV_WRITTEN = ("written", "already-set")


def _check_register_values(registry: dict) -> None:
    """Refuse, under ``--register``, a token or acronym ``project-create`` cannot take, so no
    scaffold is left that can never be registered (CR-MDB-106 §S1.2)."""
    for key, flag, pattern in (("PROJECT_TOKEN", "--token", _REGISTER_TOKEN_RE),
                               ("PROJECT_ACRONYM", "--acronym", _REGISTER_ACRONYM_RE)):
        value = registry.get(key, "")
        if not pattern.fullmatch(value):
            raise ScaffoldError(
                f"--register: {key} ({flag}) {value!r} does not match "
                f"^{pattern.pattern}$, which project-create requires")


def _registration_client(stacks: list[str]) -> Path | None:
    """The Crucible client ``init --register`` runs: the first of ``stacks`` whose entry the
    installed manifest lists with the file present (java and quarkus share ``mvn``); ``None``
    when there is none (CR-MDB-106 §S1.3)."""
    verdict, clients = load_crucible_clients()
    if verdict != DETECTED:
        return None
    for stack in stacks:
        key = requirements.STACK_CLIENT_KEYS.get(stack)
        if key and probe_crucible_client(stack, verdict, clients) == DETECTED:
            return Path(clients[key]).expanduser()
    return None


def _project_create_argv(client: Path, target: Path, schema: list[dict],
                         registry: dict) -> list[str]:
    """The ``project-create`` call, ``[sys.executable, <client>, …]``: the target, the name,
    token, acronym and orchestrator, ``--write-env``, and one ``--set KEY=VALUE`` per other
    non-empty root ``.env`` registry key, in the registry's order, unquoted; no ``--type``
    (CR-MDB-106 §S1.4)."""
    argv = [sys.executable, str(client), "project-create",
            "--project-dir", str(target.resolve()),
            "--name", registry["PROJECT_NAME"], "--token", registry["PROJECT_TOKEN"],
            "--acronym", registry["PROJECT_ACRONYM"], "--agent", registry[ORCHESTRATOR_KEY],
            "--write-env"]
    for entry in schema:
        key = entry["name"]
        value = registry.get(key, "")
        if entry["file"] != ".env" or key in _REGISTER_LEFT_OUT or not value:
            continue
        argv += ["--set", f"{key}={value}"]
    return argv


def _plan_registration(register: bool, stacks: list[str], target: Path, schema: list[dict],
                       registry: dict, dry_run: bool,
                       plan_warnings: list[str]) -> tuple[list[str] | None, dict]:
    """``init --register``'s ``project-create`` call, built before the first write, and the
    envelope fields it gives: a dry run's ``registration`` ``{planned: <argv>}``. Without
    ``--register``, no call and no fields. With no client, one warning (printed and appended
    to ``plan_warnings``) and no call, dry run included (CR-MDB-106 §S1.1/§S1.3/§S1.4)."""
    if not register:
        return None, {}
    client = _registration_client(stacks)
    if client is None:
        warning = ("--register: no Crucible client for --stacks "
                   f"{','.join(stacks)} is listed with its file present, so "
                   "project-create was not run; first: "
                   f"{requirements.requirement('crucible')['remediation']}")
        print(f"modelb-axi: warning: {warning}", file=sys.stderr)
        plan_warnings.append(warning)
        return None, {}
    argv = _project_create_argv(client, target, schema, registry)
    return argv, ({"registration": {"planned": argv}} if dry_run else {})


def _report_registration(outcome: dict, target: Path,
                         plan_warnings: list[str]) -> tuple[bool, dict]:
    """Report a written run's registration: the call's warnings (printed and appended to
    ``plan_warnings``) and follow-ups, and the stderr note when the project is not registered.
    Returns whether the key is present — the call's ``key_done``, or the root ``.env`` holding
    a key after the writes — and the envelope fields of the call's outcome (``{}`` when no call
    ran). Not registering is a warning, never an error (CR-MDB-106 §S2, §S3.2)."""
    fields: dict = {}
    if outcome:
        fields = {"registration": outcome["registration"], "followups": outcome["followups"]}
        for warning in outcome["warnings"]:
            print(f"modelb-axi: warning: {warning}", file=sys.stderr)
            plan_warnings.append(warning)
        for followup in outcome["followups"]:
            print(f"  follow-up (project-create): {followup}", file=sys.stderr)
    # §S3.2: a refusal that still wrote the key, or a key carried over without --register,
    # counts as registered, as the checked key task does.
    key_present = bool(outcome.get("key_done")) or bool(_project_key_value(target))
    if not key_present:
        print(
            "  note: the project is not registered on the Crucible board — run "
            "`modelb-axi init --register`, or `project-create … --write-env` with "
            "the project's client; the step is recorded in AGENTS.md's Setup section",
            file=sys.stderr,
        )
    return key_present, fields


def _register_project(argv: list[str], target: Path) -> dict:
    """Run ``project-create`` from ``target`` and read its outcome (CR-MDB-106 §S1.4/§S2).

    Returns ``registration`` (the envelope field), ``registered`` (``ok: true`` with
    ``envWritten`` ``written`` or ``already-set``), ``key_done`` (registered, or the root
    ``.env`` holds a key after the call), and the ``warnings`` and ``followups`` a project
    left unregistered gives: one warning naming ``project-create``, one follow-up per
    ``help`` line. Not registering is never an error."""
    client_axi: dict = {}
    try:
        result = subprocess.run(argv, cwd=target, capture_output=True, text=True,
                                timeout=PROJECT_CREATE_TIMEOUT, stdin=subprocess.DEVNULL,
                                check=False)
    except subprocess.TimeoutExpired:
        code, warning = "timeout", (f"project-create did not finish within "
                                    f"{PROJECT_CREATE_TIMEOUT}s; the project is not registered")
    except OSError as exc:
        code, warning = "unreadable", (f"project-create could not be run ({exc}); the "
                                       "project is not registered")
    else:
        try:
            decoded = toon.decode(result.stdout or "")
        except ValueError:
            decoded = {}
        found = decoded.get("axi") if isinstance(decoded, dict) else None
        client_axi = found if isinstance(found, dict) else {}
        if not client_axi:
            code, warning = "unreadable", ("project-create gave no envelope that decodes "
                                           f"(exit {result.returncode}); the project is not "
                                           "registered")
        elif (client_axi.get("ok") is True
              and client_axi.get("envWritten") in _REGISTERED_ENV_WRITTEN):
            return {"registration": {key: client_axi.get(key)
                                     for key in ("projectKey", "created", "envWritten")},
                    "registered": True, "key_done": True, "warnings": [], "followups": []}
        else:
            client_warnings = client_axi.get("warnings") or []
            first = client_warnings[0] if client_warnings else None
            # §S2.2: an ok: true answer that did not write the key is not a refusal.
            code = (first.get("code") if isinstance(first, dict) and first.get("code")
                    else "key-not-written" if client_axi.get("ok") is True else "refused")
            error = client_axi.get("error")
            warning = f"project-create did not register the project ({code})"
            if error:
                warning += f": {error}"
    registration = {"error": code}
    for key in ("projectKey", "envWritten"):
        if client_axi.get(key):
            registration[key] = client_axi[key]
    help_lines = client_axi.get("help") or []
    return {"registration": registration, "registered": False,
            "key_done": bool(_project_key_value(target)), "warnings": [warning],
            "followups": [str(line) for line in help_lines]}


def _init_declaration(target: Path, stacks: list[str], sub_projects: list[str],
                      token: str) -> tuple[str | None, dict]:
    """``init``'s ``crucible.toml`` text and its test declaration, rendered and written
    nowhere (CR-MDB-099 §S4.1/§S4.4). The text is :data:`CRUCIBLE_TOML_TEXT` for a new file;
    an existing one keeps its tables and comments, ``[gate]`` ``skip`` added only when missing
    (AC3); ``None`` leaves a file that does not parse as it is. The dict carries the step's
    ``warnings``, its ``texts`` to write and the envelope ``fields`` (a ``declaration`` key only
    for bun, rust, arduino, java, quarkus or python, §S1.8). The firmware and Maven directories come
    from the target's ``.env`` as it is before ``init`` writes it (CR-MDB-110 §S1.1,
    CR-MDB-111 §S1.1). A file that does not parse is handed to the step as it is, so the step
    lists it ``unchanged`` with the one warning rather than calling it missing."""
    warnings: list[str] = []
    path = target / CRUCIBLE_TOML_NAME
    text: str | None = CRUCIBLE_TOML_TEXT
    unparsed: str | None = None
    if path.is_file():
        existing = _read_project_text(path)
        if existing is None:
            warnings.append(f"{path} cannot be read as UTF-8 text, so it was left as it is")
            return None, {"warnings": warnings, "texts": {}, "fields": {}}
        kept = test_declaration.write_crucible_toml(
            existing, {"gate": {"skip": list(CRUCIBLE_GATE_SKIP)}}, {})
        warnings += kept["warnings"] + kept["followups"]
        text = kept["text"]
        if not test_declaration.parses(existing):
            unparsed = existing
    if not any(stack in DECLARED_STACKS for stack in stacks):
        return text, {"warnings": warnings, "texts": {}, "fields": {}}
    step = test_declaration.plan(target, stacks, verb="init",
                                 crucible_toml=text if unparsed is None else unparsed,
                                 sub_projects=sub_projects, token=token,
                                 arduino_project_dir=_firmware_dir_value(target),
                                 maven_dir=_maven_dir_value(target))
    if step["crucible_toml"] is not None:
        text = step["crucible_toml"]
    found = step["declaration"]
    if (unparsed is not None and found["schema_version"] is not None
            and CRUCIBLE_TOML_NAME not in found["unchanged"]):
        found["unchanged"].append(CRUCIBLE_TOML_NAME)
    warnings += [warning for warning in step["warnings"] if warning not in warnings]
    return text, {"warnings": warnings, "texts": step["texts"],
                  "fields": {"declaration": found}}


def _read_project_text(path: Path) -> str | None:
    """A project file's text, line endings kept; ``None`` when it cannot be read as UTF-8."""
    try:
        return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _agents_declaration(root: Path, stacks: list[str]) -> dict:
    """``agents``' test declaration, rendered and written nowhere (CR-MDB-099 §S4.2/§S4.4):
    ``warnings``, ``texts`` (``crucible.toml`` among them when it changes) and the envelope
    ``fields``."""
    if not any(stack in DECLARED_STACKS for stack in stacks):
        return {"warnings": [], "texts": {}, "fields": {}}
    return _project_declaration(root, stacks, "agents")


def _project_declaration(root: Path, stacks: list[str], verb: str) -> dict:
    """The test declaration step of ``agents`` or ``migrate`` over an existing project, every
    sub-project's files included (CR-MDB-099 §S3.5): ``warnings``, ``texts`` (``crucible.toml``
    among them when it changes), the envelope ``fields``, and ``followups_if_written``: the
    follow-ups that hold only once their file is written. Writes nothing."""
    path = root / CRUCIBLE_TOML_NAME
    text = _read_project_text(path) if path.is_file() else None
    sub_projects = [Path(rel).parent.as_posix() for rel in _sub_project_envs(root)]
    step = test_declaration.plan(root, stacks, verb=verb, crucible_toml=text,
                                 sub_projects=sub_projects,
                                 arduino_project_dir=_firmware_dir_value(root),
                                 maven_dir=_maven_dir_value(root))
    texts = dict(step["texts"])
    if step["crucible_toml"] is not None:
        texts[CRUCIBLE_TOML_NAME] = step["crucible_toml"]
    return {"warnings": step["warnings"], "texts": texts,
            "fields": {"declaration": step["declaration"]},
            "followups_if_written": step["followups_if_written"]}


def _migrate_declaration(root: Path, stacks: list[str], prompts: dict) -> dict:
    """``migrate``'s test declaration, rendered and asked about before the first write
    (CR-MDB-099 §S6.1–§S6.4). An interactive run shows each changed file's declaration on
    stderr and asks once per file; a "no" drops that file from ``texts``, lists it
    ``unchanged``, drops the follow-ups that hold only once it is written and records a
    follow-up. Returns what :func:`_project_declaration` does."""
    if not any(stack in DECLARED_STACKS for stack in stacks):
        return {"warnings": [], "texts": {}, "fields": {}}
    declared = _project_declaration(root, stacks, "migrate")
    if not prompts["interactive"]:
        return declared
    found = declared["fields"]["declaration"]
    for rel in list(declared["texts"]):
        after = declared["texts"][rel]
        before = _read_project_text(root / rel) or ""
        print(f"modelb-axi: the test declaration migrate would write to {rel}:",
              file=sys.stderr)
        for line in difflib.unified_diff(before.splitlines(), after.splitlines(),
                                         fromfile=rel, tofile=rel, lineterm=""):
            print(f"  {line}", file=sys.stderr)
        if prompts["confirm"](f"Write the test declaration to {rel}?", True):
            continue
        del declared["texts"][rel]
        found["written"].remove(rel)
        found["unchanged"].append(rel)
        for followup in declared["followups_if_written"].get(rel, []):
            found["followups"].remove(followup)
        found["followups"].append(
            f"{rel} was left as it is, as answered; run `modelb-axi migrate` again to write "
            "its test declaration")
    return declared


def _read_env_value(env_path: Path, key: str, *, keep_quotes: bool = False,
                    last: bool = False) -> str | None:
    """The value of ``key`` in a ``KEY=VALUE`` registry file, or None. A
    double-quoted value (how :func:`_render_registry` writes one containing
    whitespace, CR-MDB-047 §S2) is returned without its quotes, unless
    ``keep_quotes``. The first line naming ``key`` is read, or the last when
    ``last`` (how a Crucible client reads its ``.env``)."""
    found = None
    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        name, _, value = stripped.partition("=")
        if name.strip() == key:
            value = value.strip()
            if not keep_quotes and len(value) >= 2 and value[0] == value[-1] == '"':
                value = value[1:-1]
            if not last:
                return value
            found = value
    return found


def _set_env_value(env_path: Path, key: str, value: str) -> bool:
    """Set ``key=value`` in a registry file, replacing an existing ``key``
    line in place or appending one; atomic. Returns False (and writes
    nothing) when the file already carries exactly that line. Read as bytes, with no
    newline translation, so every other byte is kept (CR-MDB-082 §S5.3): a replaced
    line keeps its own ending, and an appended one takes the file's
    (:func:`_gitignore_eol`)."""
    text = env_path.read_bytes().decode("utf-8")
    lines = text.splitlines(keepends=True)
    eol = _gitignore_eol(text)
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("#") or "=" not in stripped:
            continue
        if stripped.partition("=")[0].strip() == key:
            new_line = f"{key}={value}" + line[len(line.rstrip("\r\n")):]
            if line == new_line:
                return False
            lines[idx] = new_line
            break
    else:
        if lines and not lines[-1].endswith(("\n", "\r")):
            lines[-1] += eol
        lines.append(f"{key}={value}{eol}")
    atomic_write(env_path, "".join(lines).encode("utf-8"))
    return True


def _prerender_agents_renders(home: Path, stacks: list[str], harnesses: list[str]) -> dict:
    """Every render ``agents`` places, in memory before the first write — shared by
    ``agents`` and ``migrate`` (CR-MDB-082 §S4.1): the agent definitions and the stack
    skills and per-project bundles, with the sources and the recorded tool verdicts the
    placing step needs. A render failure is a :class:`ScaffoldError`."""
    sources = _agent_sources(home)
    # CR-MDB-045 §S8: the agents match the installation's recorded
    # lean-ctx verdict, read on every run (never probed).
    tools, _unrecorded = read_tool_verdicts(load_install_toml(home), stacks)
    # CR-MDB-045 §S8: rendered in memory before the first write.
    agent_texts = _prerender_agents(stacks, harnesses, sources, tools)
    # CR-MDB-085 §S1.4: the stack skills, rendered with the agents and
    # before the first write — only where the agent definitions render.
    # CR-MDB-120 §S2.1/§S2.3: the per-project bundles, by the same rule,
    # placed with the stack skills and named in the same report.
    skill_texts = ({**_prerender_stack_skills(stacks, sources)[0],
                    **_prerender_project_bundles(stacks, sources)[0]}
                   if _renders_agents(harnesses) else {})
    return {"sources": sources, "tools": tools, "agent_texts": agent_texts,
            "skill_texts": skill_texts}


def _place_agents_renders(root: Path, stacks: list[str], harnesses: list[str],
                          renders: dict, force_managed: bool, report: dict,
                          *, dry_run: bool = False) -> None:
    """Place :func:`_prerender_agents_renders`' renders under ``root`` by the ownership
    rules, filling ``report`` — shared by ``agents`` and ``migrate`` (CR-MDB-082 §S4.1).
    With ``dry_run`` every placer reports its plan and writes nothing (§S2.2)."""
    templates_dir, stacks_dir = renders["sources"]
    lean_ctx = renders["tools"].get("lean-ctx") == TOOL_PRESENT
    agents.render_project(
        root, stacks, harnesses, templates_dir, stacks_dir,
        force_managed=force_managed, report=report,
        lean_ctx=lean_ctx, rendered=renders["agent_texts"], dry_run=dry_run,
    )
    # CR-MDB-085 §S1.4: the stack skills, by the same rules; a re-render
    # writes and never deletes.
    stack_skills.place_skills(root, renders["skill_texts"], force_managed, report,
                              dry_run=dry_run)
    # CR-MDB-077 §S3: the permission policy, for a Pi project, as
    # `init` places it; reported beside the agent files.
    if "pi" in harnesses:
        permission_policy.place_project_policy(
            root, force_managed=force_managed, report=report, lean_ctx=lean_ctx,
            dry_run=dry_run,
        )
        # CR-MDB-121 §S2: beside it, the owned extension that removes Pi's
        # `bash` with lean-ctx; without it an intact copy is removed.
        permission_policy.place_no_bash_extension(
            root, force_managed=force_managed, report=report, lean_ctx=lean_ctx,
            dry_run=dry_run,
        )
    # CR-MDB-091 §S3: the project's lean-ctx config, as `init` places
    # it, whatever the harnesses and the recorded lean-ctx verdict.
    lean_ctx_config.place_project_config(
        root, force_managed=force_managed, report=report, dry_run=dry_run,
    )


def _no_emitter_warnings(harnesses: list[str]) -> list[str]:
    """The warning of a harness set with no agent emitter, shared by ``agents`` and
    ``migrate``; empty when one renders."""
    if _renders_agents(harnesses):
        return []
    return ["no installed harness has an agent emitter; nothing rendered "
            f"(harnesses: {', '.join(harnesses)})"]


def _pi_trust_fields(root: Path, harnesses: list[str], force_managed: bool,
                     warnings: list[str], *, dry_run: bool = False) -> dict:
    """The envelope's trust fields, shared by ``agents`` and ``migrate`` (CR-MDB-082
    §S4.1); empty when Pi is not among the harnesses. With ``dry_run``,
    ``trust_root``'s plan: ``planned``, the state before the write, no warning (§S2.3)."""
    if "pi" not in harnesses:
        return {}
    # CR-MDB-095 §S2.6: the trust step, when Pi is among the harnesses; its
    # outcome never changes `ok` or the exit code. Its warning is printed
    # with the others by the caller.
    return _trust_step(root, force_managed=force_managed,
                       dry_run=dry_run, warnings=warnings, echo=False)


def _no_definitions_warnings(report: dict) -> list[str]:
    """One warning per stack that rendered no agent definition."""
    return [f"stack {stack!r} has no agent definitions; none rendered"
            for stack in report["no_definitions"]]


def run_agents(args: argparse.Namespace, home: Path, project_root: Path | None = None) -> int:
    """Entry for the ``agents`` subcommand (CR-MDB-025 §S6): re-render the
    agent definitions of the project in the current directory from its
    ``PROJECT_STACKS``; ``--stacks`` changes the set and rewrites
    ``PROJECT_STACKS``. Emits one AXI envelope (verb ``agents``) on stdout
    listing written, unchanged, skipped and unmanaged files. For a Pi
    project the permission policy is placed after the agents, under the same
    ownership rules and recorded lean-ctx verdict (CR-MDB-077 §S3); then the
    lean-ctx project config, for every project (CR-MDB-091 §S3). Returns
    the process exit code."""
    print("modelb-axi: agents — re-render project agent definitions, the "
          "permission policy and the lean-ctx project config", file=sys.stderr)
    root = project_root if project_root is not None else Path.cwd()
    env_path = root / ".env"
    requested = getattr(args, "stacks", None)
    force_managed = bool(getattr(args, "force_managed", False))
    try:
        # CR-MDB-094 §S1.6: never inside a linked worktree.
        _refuse_linked_worktree(root)
        if not env_path.is_file():
            raise ScaffoldError(
                f"no .env in {root}; run `modelb-axi agents` from the root "
                "of a project scaffolded by `modelb-axi init`"
            )
        # CR-MDB-094 §S1.5/§S3.2: the opt-out the committed block records,
        # and the block's form, validated before the first write.
        tracked_renders = read_gitignore_tracked(root)
        if requested:
            stacks = parse_stacks(requested)
        else:
            # CR-MDB-043 §S2: read through the schema reader.
            recorded = read_registry_value(
                root, load_schema(PROJECT_SCHEMA_PATH), PROJECT_STACKS_KEY)
            if not recorded:
                raise ScaffoldError(
                    f"{env_path} records no {PROJECT_STACKS_KEY}; pass "
                    "--stacks <csv> to render and record the project's stacks"
                )
            stacks = parse_stacks(recorded)
        harnesses, harness_source = resolve_harnesses(home, None)
        renders = _prerender_agents_renders(home, stacks, harnesses)
        # CR-MDB-099 §S4.2/§S4.4: the test declaration is read, detected,
        # validated and rendered before the first write; never a prompt.
        declared = _agents_declaration(root, stacks)
    except (ScaffoldError, UnknownHarnessError) as exc:
        print(f"modelb-axi: error: {exc}", file=sys.stderr)
        print(envelope("agents", False, warnings=[str(exc)], project=str(root)))
        return 2

    print(f"  harnesses ({harness_source}): {', '.join(harnesses)}", file=sys.stderr)
    print(f"  stacks: {', '.join(stacks)}", file=sys.stderr)
    report: dict = {}
    try:
        _place_agents_renders(root, stacks, harnesses, renders, force_managed, report)
        if requested:
            _set_env_value(env_path, PROJECT_STACKS_KEY, ",".join(stacks))
        # CR-MDB-094 §S1.5/§S2: the managed block, after the renders, then
        # the tracked copies it covers — reported, never untracked.
        gitignore = apply_gitignore_block(root, tracked_renders)
        tracked_ignored = _tracked_ignored(root, tracked_renders)
        # CR-MDB-099 §S4.3: declaration-scoped edits to the project's own files.
        for rel, text in declared["texts"].items():
            atomic_write(root / rel, text.encode("utf-8"))
    except (OSError, ScaffoldError) as exc:
        print(f"modelb-axi: error: {exc}", file=sys.stderr)
        print(envelope(
            "agents", False, warnings=[str(exc)], project=str(root), **report,
        ))
        return 3

    warnings = _no_emitter_warnings(harnesses)
    warnings += _ownership_warnings(report["skipped"], report["unmanaged"])
    trust_fields = _pi_trust_fields(root, harnesses, force_managed, warnings)
    warnings += _no_definitions_warnings(report)
    warnings += declared["warnings"]
    # CR-MDB-139 item 3: an opt-out the project's own lines undo.
    warnings += gitignore.get("warnings", [])
    # CR-MDB-068 §S6: a new stack set does not re-render a managed release
    # workflow — say so, and name the verb that does.
    if requested and _managed_release_workflow(root):
        warnings.append(
            f"{workflows.RELEASE_YML} is not re-rendered for the new stacks; run "
            "`modelb-axi release-workflow` to re-render it"
        )
    for message in warnings:
        print(f"modelb-axi: warning: {message}", file=sys.stderr)
    for line in _gitignore_advice(gitignore, tracked_ignored):
        print(f"modelb-axi: note: {line}", file=sys.stderr)
    print(envelope(
        "agents", True,
        warnings=warnings,
        project=str(root),
        stacks=stacks,
        harnesses=harnesses,
        harness_source=harness_source,
        force_managed=force_managed,
        **report,
        **trust_fields,
        gitignore=gitignore,
        tracked_ignored=tracked_ignored,
        **declared["fields"],
    ))
    return 0


def _git_output(root: Path, *args: str) -> str | None:
    """``git -C root <args>``'s stdout, or ``None`` when git is absent or the command fails
    (``root`` not in a git repository)."""
    try:
        result = subprocess.run(
            ["git", "-C", str(root), *args], capture_output=True, text=True,
            timeout=_SUBPROCESS_TIMEOUT, stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout if result.returncode == 0 else None


def _refuse_linked_worktree(root: Path, verb: str = "agents") -> None:
    """Raise :class:`ScaffoldError` naming the main tree when ``root`` is in a linked
    worktree, where ``git rev-parse --git-dir`` differs from ``--git-common-dir``
    (CR-MDB-094 §S1.6): there the writes would replace the links with regular files or
    write into the main tree through them. The message names ``verb``, the verb to run
    from the main tree (CR-MDB-082 §S1.3)."""
    out = _git_output(root, "rev-parse", "--path-format=absolute",
                      "--git-dir", "--git-common-dir")
    if out is None:
        return
    dirs = out.splitlines()
    if len(dirs) != 2 or Path(dirs[0]).resolve() == Path(dirs[1]).resolve():
        return
    main_tree = Path(dirs[1]).resolve().parent
    raise ScaffoldError(
        f"{root} is a linked git worktree; run `modelb-axi {verb}` from the main tree, "
        f"{main_tree}, whose renders the worktree reaches through its links"
    )


def _covered_by_block(rel: str, tracked) -> bool:
    """Whether the block line of a path not in ``tracked`` covers the repository-relative
    file ``rel`` (CR-MDB-094 §S1.1/§S2.1)."""
    covered = {
        ".pi": rel == ".pi" or rel.startswith(".pi/"),
        ".lean-ctx.toml": rel == ".lean-ctx.toml",
        ".lean-ctx": rel.startswith(".lean-ctx/"),
        ".env": rel.rsplit("/", 1)[-1] == ".env",
    }
    return any(hit and path not in tracked for path, hit in covered.items())


def _tracked_ignored(root: Path, tracked, *, planned: bool = False) -> list[str]:
    """Every tracked file under ``root`` that a block line covers, as git lists it
    (CR-MDB-094 §S2.1); empty when ``root`` is not in a git repository. ``planned``
    is a dry run whose block write is only planned (CR-MDB-082 §S2.2): git cannot see
    the unwritten block, so every tracked file is listed and the block's own lines
    decide. That plan is an approximation in one case: a ``!`` rule after the block
    re-includes a path git would then not ignore, and the plan still lists it."""
    if planned:
        out = _git_output(root, "ls-files", "-c")
    else:
        out = _git_output(root, "ls-files", "-ci", "--exclude-standard")
    if out is None:
        return []
    return [rel for rel in out.splitlines() if _covered_by_block(rel, tracked)]


def _gitignore_advice(gitignore: dict, tracked_ignored: list[str]) -> list[str]:
    """The stderr lines for the block's outcome and the tracked report (CR-MDB-094
    §S1.5/§S2.2): commit a changed ``.gitignore``; untrack the tracked copies, with the
    R6 warnings."""
    lines: list[str] = []
    # CR-MDB-139 item 3: a removed block is a write to commit like the others.
    if gitignore["action"] in ("created", "added", "updated", "removed"):
        what = (f"{gitignore['path']}'s modelb-axi block was removed"
                if gitignore["action"] == "removed"
                else f"{gitignore['path']} was {gitignore['action']}")
        lines.append(
            f"{what}; commit it, so a worktree made "
            "from the base gets its links and `finish` finds the main tree clean"
        )
    if not tracked_ignored:
        return lines
    paths: list[str] = []
    for rel in tracked_ignored:
        path = ".pi" if rel.startswith(".pi/") else rel
        if path not in paths:
            paths.append(path)
    lines.append(
        "tracked copies of ignored generated files: " + ", ".join(tracked_ignored)
        + f"; untrack them, keeping them on disk, with `git rm -r --cached {' '.join(paths)}`"
    )
    lines.append(
        "untrack them on master and develop together: checking out a branch that still "
        "tracks a file overwrites the local copy, and switching back deletes it"
    )
    lines.append("after such a loss, `modelb-axi migrate` re-renders .pi, the hook wiring "
                 "included, and .lean-ctx.toml")
    if any(rel.rsplit("/", 1)[-1] == ".env" for rel in tracked_ignored):
        lines.append("back up every .env named first: no verb recreates it")
    return lines


def _trust_step(root: Path, *, force_managed: bool, dry_run: bool,
                warnings: list[str], echo: bool = True) -> dict:
    """Run :func:`project_trust.trust_root` for ``root`` against Pi's agent
    dir (CR-MDB-095 §S2.5/§S2.6) and return the envelope's ``trust`` and
    ``trust_write``. The run's one ``/trust`` warning (§S2.7), if any, is
    appended to ``warnings`` and, when ``echo``, printed to stderr."""
    result = project_trust.trust_root(
        root, resolve_agent_dir(), force_managed=force_managed, dry_run=dry_run,
    )
    warning = project_trust.outcome_warning(result)
    if warning is not None:
        if echo:
            print(f"modelb-axi: warning: {warning}", file=sys.stderr)
        warnings.append(warning)
    return {"trust": result["trust"], "trust_write": result["trust_write"]}


def _release_registry(root: Path, requested: str | None,
                      targets_hint: str) -> tuple[list[str], str]:
    """``(stacks, canonical RELEASE_TARGETS value)`` of the project at ``root``, read from its
    ``.env`` through the schema reader and validated as ``init`` validates them — shared by the
    ``release-workflow`` and ``release-check`` verbs (CR-MDB-068 §S6, CR-MDB-071 §S5).
    ``requested`` (a ``--release-targets`` value) replaces the recorded targets; ``targets_hint``
    ends the refusal of an absent ``RELEASE_TARGETS``. Raises :class:`ScaffoldError`."""
    env_path = root / ".env"
    schema = load_schema(PROJECT_SCHEMA_PATH)
    recorded_stacks = read_registry_value(root, schema, PROJECT_STACKS_KEY)
    if not recorded_stacks:
        raise ScaffoldError(
            f"{env_path} records no {PROJECT_STACKS_KEY}; set the project's stacks "
            "with `modelb-axi agents --stacks <csv>`"
        )
    stacks = parse_stacks(recorded_stacks)
    value = requested
    if value is None:
        value = read_registry_value(root, schema, RELEASE_TARGETS_KEY)
        if value is None:
            raise ScaffoldError(f"{env_path} records no {RELEASE_TARGETS_KEY}; {targets_hint}")
    try:
        value = _check_release_targets_csv(value)
    except ValueError as exc:
        raise ScaffoldError(
            f"{RELEASE_TARGETS_KEY} (--release-targets): value {value!r} {exc}") from exc
    return stacks, value


#: CR-MDB-115 §S1: the root-``.env`` key recording the project's visibility, ``public`` or
#: ``private``, by which the release workflow is rendered (§S3).
PROJECT_VISIBILITY_KEY = "PROJECT_VISIBILITY"
#: CR-MDB-115 §S3: the values :func:`workflows.render` takes for ``visibility``.
_VISIBILITIES = ("public", "private")
#: The visibility a project recording none is rendered by, until §S1's settle step.
_DEFAULT_VISIBILITY = "private"


def _recorded_visibility(root: Path) -> str | None:
    """The ``PROJECT_VISIBILITY`` recorded in the root ``.env`` of ``root``, or None when absent or
    empty (CR-MDB-115 §S2). Read through the schema reader, offline: no ``gh`` runs for it."""
    return read_registry_value(root, load_schema(PROJECT_SCHEMA_PATH),
                               PROJECT_VISIBILITY_KEY) or None


#: CR-MDB-123 §S3 (R3): the root-``.env`` key recording the project's production branch, by
#: which every render names the branch the release workflow releases from.
PRODUCTION_BRANCH_KEY = "PRODUCTION_BRANCH"


def _recorded_production_branch(root: Path) -> tuple[str, str | None]:
    """``(branch, warning)``: the ``PRODUCTION_BRANCH`` recorded in the root ``.env`` of
    ``root`` and no warning; else the branch :func:`production_branch` derives from the
    repository, written nowhere, and a warning saying so and pointing to ``modelb-axi migrate``
    to record it (CR-MDB-123 §S3.2/§S3.3): what ``release-workflow`` and ``release-check``
    render by. Validation is :func:`workflows.render`'s."""
    recorded = read_registry_value(root, load_schema(PROJECT_SCHEMA_PATH), PRODUCTION_BRANCH_KEY)
    if recorded:
        return recorded, None
    derived = production_branch(root)
    return derived, (f"{root / '.env'} records no {PRODUCTION_BRANCH_KEY}: derived "
                     f"{derived!r} from the repository and rendered by it; run `modelb-axi "
                     "migrate` to record it")


def run_release_workflow(args: argparse.Namespace, home: Path,
                         project_root: Path | None = None) -> int:
    """Entry for the ``release-workflow`` subcommand (CR-MDB-068 §S6): re-render
    the release workflow and its two scripts of the project in the current
    directory from its ``PROJECT_STACKS`` and ``RELEASE_TARGETS``;
    ``--release-targets`` replaces the set and records it in ``.env``. The
    files are rendered in memory, then written under the ownership rules.
    Emits one AXI envelope (verb ``release-workflow``); exit 2 on a refusal,
    3 on an I/O error."""
    print("modelb-axi: release-workflow — re-render the project's release workflow",
          file=sys.stderr)
    root = project_root if project_root is not None else Path.cwd()
    env_path = root / ".env"
    requested = getattr(args, "release_targets", None)
    visibility_flag = getattr(args, "visibility", None)
    force_managed = bool(getattr(args, "force_managed", False))
    try:
        if visibility_flag is not None and visibility_flag not in _VISIBILITIES:
            raise ScaffoldError(
                f"--visibility: value {visibility_flag!r} is not one of: "
                f"{', '.join(_VISIBILITIES)}")
        if not env_path.is_file():
            raise ScaffoldError(
                f"no .env in {root}; run `modelb-axi release-workflow` from the root "
                "of a project scaffolded by `modelb-axi init`"
            )
        stacks, value = _release_registry(
            root, requested,
            "pass --release-targets <csv> (or \"\" for no target) to render and "
            "record where a release publishes")
        targets = _release_targets(value)
        # CR-MDB-115 §S2: the flag, else the recorded value, else one settled as §S1 does
        # (gh, else private); a value not recorded is written after the files are placed.
        visibility_warning = None
        if visibility_flag is not None:
            visibility = {"value": visibility_flag, "source": "flag"}
        elif (recorded := _recorded_visibility(root)) is not None:
            visibility = {"value": recorded, "source": "recorded"}
        else:
            visibility, visibility_warning = _settle_visibility(root, None)
        try:
            # CR-MDB-123 §S3.2: rendered by the recorded production branch, never rewritten;
            # with none recorded, by the derived one, and a warning says so.
            branch, branch_warning = _recorded_production_branch(root)
            texts = workflows.render(stacks, targets, _workflow_sources(home),
                                     visibility=visibility["value"],
                                     production_branch=branch)
        except (OSError, ValueError) as exc:
            raise ScaffoldError(f"the release workflow cannot be rendered: {exc}") from exc
    except ScaffoldError as exc:
        print(f"modelb-axi: error: {exc}", file=sys.stderr)
        print(envelope("release-workflow", False, warnings=[str(exc)], project=str(root)))
        return 2

    print(f"  stacks: {', '.join(stacks)}", file=sys.stderr)
    print(f"  targets: {', '.join(targets) or '(none)'}", file=sys.stderr)
    report: dict = {}
    try:
        _place_release_files(root, texts, force_managed, report)
        if requested is not None:
            _set_env_value(env_path, RELEASE_TARGETS_KEY, value)
        if visibility["source"] != "recorded":
            # As init and migrate place it: in place, else directly after RELEASE_TARGETS.
            env_lines = _read_env_lines(env_path)
            placed = _with_visibility_line(env_lines, visibility["value"])
            if placed != env_lines:
                atomic_write(env_path, "".join(placed).encode("utf-8"))
    except OSError as exc:
        print(f"modelb-axi: error: {exc}", file=sys.stderr)
        print(envelope(
            "release-workflow", False, warnings=[str(exc)], project=str(root), **report,
        ))
        return 3

    warnings = _ownership_warnings(report["skipped"], report["unmanaged"])
    if visibility_warning:
        warnings.append(visibility_warning)
    if branch_warning:
        warnings.append(branch_warning)
    for message in warnings:
        print(f"modelb-axi: warning: {message}", file=sys.stderr)
    print(envelope(
        "release-workflow", True,
        warnings=warnings,
        project=str(root),
        stacks=stacks,
        targets=targets,
        force_managed=force_managed,
        visibility=visibility,
        **report,
    ))
    return 0


# ------------------------------------------------------------------ migrate (CR-MDB-082) ----

#: CR-MDB-082 §S4.3: the warning of a project recording no ``RELEASE_TARGETS``.
_NO_RELEASE_TARGETS_WARNING = (
    f".env records no {RELEASE_TARGETS_KEY}; the release workflow is not rendered: run "
    "`modelb-axi release-workflow --release-targets <csv>` (or \"\" for no target) to render "
    "and record it"
)
#: The file report's lists, each sorted in ``migrate``'s envelope (CR-MDB-082 §S1.4).
_MIGRATE_FILE_LISTS = ("written", "unchanged", "skipped", "unmanaged", "adopted", "removed")


#: The registry key ``migrate`` writes last: the Model B version that last rendered
#: the project (CR-MDB-082 §S5).
MODELB_VERSION_KEY = "MODELB_VERSION"
#: The orchestrator key's retired name, renamed or dropped by ``migrate`` (CR-MDB-082 §S6.1).
_RETIRED_ORCHESTRATOR_KEY = "ORCHESTRATOR_LABEL"
#: Directories the sub-project walk never enters, besides any whose name starts with
#: ``.`` (CR-MDB-082 §S6.1).
_WALK_SKIPPED_DIRS = frozenset({"node_modules", "target"})
#: The hook extension whose presence gives the hooks signal multi (CR-MDB-082 §S6.3).
_WORKTREE_GUARD = "block-write-outside-worktree"
_MODE_NOT_CONFIRMED = (
    f"{ORCHESTRATION_MODE_KEY} not confirmed; re-run with --mode solo|multi:<N>")


def _registry_entry(rel: str, key: str, action: str, *, from_: str | None = None,
                    to: str | None = None, value: str | None = None) -> dict:
    """One ``registry`` entry of ``migrate``'s envelope (CR-MDB-082 §S1.4): every entry
    carries the one key set ``file, key, action, from, to, value``, in that order, with
    None for a field its action does not use."""
    return {"file": rel, "key": key, "action": action, "from": from_, "to": to,
            "value": value}


def _env_key(line: str) -> str | None:
    """The key of one ``KEY=VALUE`` registry line, or None for a blank line, a
    comment or a line with no ``=``."""
    stripped = line.strip()
    if not stripped or stripped.startswith("#") or "=" not in stripped:
        return None
    return stripped.partition("=")[0].strip()


def _env_line_value(line: str) -> str:
    """The value of one ``KEY=VALUE`` line, read as :func:`_read_env_value` reads it."""
    value = line.strip().partition("=")[2].strip()
    if len(value) >= 2 and value[0] == value[-1] == '"':
        value = value[1:-1]
    return value


def _env_value(lines: list[str], key: str) -> str | None:
    """The value of the first ``key`` line of ``lines``, or None."""
    return next((_env_line_value(line) for line in lines if _env_key(line) == key), None)


def _read_env_lines(path: Path) -> list[str]:
    """``path``'s lines with their endings, every byte kept. A file that is not UTF-8
    is a :class:`ScaffoldError` in the pre-write refusal's form (CR-MDB-082 §S1.3):
    ``cannot read <path>: not UTF-8``."""
    try:
        return path.read_bytes().decode("utf-8").splitlines(keepends=True)
    except UnicodeDecodeError as exc:
        raise ScaffoldError(f"cannot read {path}: not UTF-8") from exc


def _sub_project_envs(root: Path) -> list[str]:
    """The project-relative paths of the sub-project ``.env`` files (CR-MDB-082 §S6.1):
    a ``.env`` below ``root`` recording ``PROJECT_TOKEN`` and not ``PROJECT_STACKS``,
    found by a walk that never enters ``.git``, ``.worktrees``, ``node_modules``,
    ``target``, a ``.``-named directory or a symlinked one (which may lead outside the
    root), never descends into a directory below the root holding ``.git`` (a nested
    repository or a submodule), and on each path stops at the first ``.env`` below the
    root. Sorted."""
    found: list[str] = []
    for current, dirs, _files in os.walk(root):
        here = Path(current)
        keep = []
        for name in sorted(dirs):
            child = here / name
            if name.startswith(".") or name in _WALK_SKIPPED_DIRS or child.is_symlink():
                continue
            if os.path.lexists(child / ".git"):
                continue
            env = child / ".env"
            if env.is_file():
                lines = _read_env_lines(env)
                if _env_value(lines, "PROJECT_TOKEN") and not _env_value(lines, PROJECT_STACKS_KEY):
                    found.append(env.relative_to(root).as_posix())
                continue
            keep.append(name)
        dirs[:] = keep
    return sorted(found)


def _orchestrator_repair(rel: str, lines: list[str]) -> tuple[list[str], dict | None, str | None]:
    """The orchestrator key's rename or drop in one ``.env`` (CR-MDB-082 §S6.1): an
    ``ORCHESTRATOR_LABEL`` line with no ``WORKFLOW_ORCHESTRATOR`` is rewritten in
    place with the same value text; beside one it is deleted, with a warning when the
    values differ; with neither key, a warning and nothing derived. Returns the new
    lines, the entry (or None) and the warning (or None)."""
    old_at = [i for i, line in enumerate(lines) if _env_key(line) == _RETIRED_ORCHESTRATOR_KEY]
    current = _env_value(lines, ORCHESTRATOR_KEY)
    if not old_at:
        if current is None:
            return lines, None, (
                f"{rel} records no {ORCHESTRATOR_KEY}; add it by hand (vidushi-<token> solo, "
                "Mainline-<token> multi): bootstrap stops without it")
        return lines, None, None
    if current is None:
        line = lines[old_at[0]]
        lead = line[:len(line) - len(line.lstrip())]
        renamed = lead + ORCHESTRATOR_KEY + line[line.index("="):]
        out = [renamed if i == old_at[0] else text
               for i, text in enumerate(lines) if i == old_at[0] or i not in old_at]
        return out, _registry_entry(rel, ORCHESTRATOR_KEY, "renamed",
                                    from_=_RETIRED_ORCHESTRATOR_KEY), None
    old_value = _env_line_value(lines[old_at[0]])
    warning = None
    if old_value != current:
        warning = (f"{rel} carried {_RETIRED_ORCHESTRATOR_KEY}={old_value} beside "
                   f"{ORCHESTRATOR_KEY}={current}; kept {ORCHESTRATOR_KEY}")
    out = [text for i, text in enumerate(lines) if i not in old_at]
    return out, _registry_entry(rel, ORCHESTRATOR_KEY, "dropped",
                                from_=_RETIRED_ORCHESTRATOR_KEY), warning


def _with_mode_line(lines: list[str], mode: str) -> list[str]:
    """``lines`` with ``ORCHESTRATION_MODE=<mode>`` directly before the
    ``WORKFLOW_ORCHESTRATOR`` line, or appended when there is none (CR-MDB-082 §S6.3);
    the line takes the file's ending (:func:`_gitignore_eol`)."""
    eol = _gitignore_eol("".join(lines))
    new_line = f"{ORCHESTRATION_MODE_KEY}={mode}{eol}"
    at = next((i for i, line in enumerate(lines) if _env_key(line) == ORCHESTRATOR_KEY), None)
    if at is not None:
        return lines[:at] + [new_line] + lines[at:]
    out = list(lines)
    if out and not out[-1].endswith(("\n", "\r")):
        out[-1] += eol
    return out + [new_line]


def _prefix_signal(orchestrator: str | None) -> str | None:
    """The prefix signal (CR-MDB-082 §S6.3): ``vidushi-`` gives solo, ``Mainline-``
    gives multi; any other value, or none, gives none."""
    if orchestrator and orchestrator.startswith("vidushi-"):
        return "solo"
    if orchestrator and orchestrator.startswith("Mainline-"):
        return "multi"
    return None


def _hooks_signal(root: Path) -> str | None:
    """The hooks signal (CR-MDB-082 §S6.3): over the top-level ``.pi/extensions/<c>.ts``
    with ``<c>`` in Model B's command set whose state is intact, hand-modified or
    legacy, multi when the worktree guard is among them, solo when it is not; none
    when there is no such file."""
    ours = []
    for command in sorted(_hook_command_set()):
        rel = f"{_HOOK_EXTENSIONS_DIR}/{command}.ts"
        path = root / rel
        if path.is_symlink() or not path.is_file():
            continue
        state = hooks.ownership_state(rel, path.read_bytes().decode("utf-8", errors="replace"))
        if state != agents.NOT_OWNED:
            ours.append(command)
    if not ours:
        return None
    return "multi" if _WORKTREE_GUARD in ours else "solo"


def _signals_text(prefix: str | None, hooks_signal: str | None) -> str:
    """``<signals>`` (CR-MDB-082 §S6.3): the signals that gave a value, prefix first,
    joined by ``; ``, or ``no signal``."""
    parts = []
    if prefix == "solo":
        parts.append(f"{ORCHESTRATOR_KEY} prefix vidushi- \u2192 solo")
    elif prefix == "multi":
        parts.append(f"{ORCHESTRATOR_KEY} prefix Mainline- \u2192 multi")
    if hooks_signal == "multi":
        parts.append(f"compiled hooks ({_WORKTREE_GUARD}.ts present) \u2192 multi")
    elif hooks_signal == "solo":
        parts.append(f"compiled hooks ({_WORKTREE_GUARD}.ts absent) \u2192 solo")
    return "; ".join(parts) or "no signal"


def _infer_mode(prefix: str | None, hooks_signal: str | None) -> str | None:
    """The inference table (CR-MDB-082 §S6.3): ``solo``, ``multi``, ``unclear`` or None."""
    given = {signal for signal in (prefix, hooks_signal) if signal is not None}
    if not given:
        return None
    return given.pop() if len(given) == 1 else "unclear"


def _check_mode_value(value: str, source: str) -> str:
    """``value`` by the ``orchestration_mode`` rule, refused in ``_release_registry``'s
    composed form, ``ORCHESTRATION_MODE (<source>): value <value!r> <message>``."""
    try:
        return _check_orchestration_mode(value)
    except ValueError as exc:
        raise ScaffoldError(
            f"{ORCHESTRATION_MODE_KEY} ({source}): value {value!r} {exc}") from exc


def _settle_mode(root: Path, recorded: str | None, orchestrator: str | None,
                 mode_flag: str | None, prompts: dict) -> dict:
    """The mode a ``migrate`` run uses, and its source (CR-MDB-082 §S6.3, refusal 7):
    an invalid ``--mode`` refused first; a recorded mode validated, used, and never
    changed by a differing ``--mode``; else ``--mode``, or the inference — written when
    it is the clear ``solo``, confirmed or answered when the run is interactive, and
    refused otherwise. ``prompts`` holds ``interactive``, ``confirm`` and ``ask``."""
    flag = _check_mode_value(mode_flag, "--mode") if mode_flag is not None else None
    if recorded is not None:
        value = _check_mode_value(recorded, ".env")
        if flag is not None and flag != value:
            raise ScaffoldError(
                f".env records {ORCHESTRATION_MODE_KEY}={value}; migrate does not change a "
                "recorded mode")
        return {"value": value, "source": "recorded"}
    if flag is not None:
        return {"value": flag, "source": "flag"}
    prefix, hooks_signal = _prefix_signal(orchestrator), _hooks_signal(root)
    inference = _infer_mode(prefix, hooks_signal)
    signals = _signals_text(prefix, hooks_signal)
    if not prompts["interactive"]:
        if inference == "solo":
            return {"value": "solo", "source": "inferred"}
        if inference == "multi":
            raise ScaffoldError(
                f"{ORCHESTRATION_MODE_KEY} is not recorded and was inferred as multi from "
                f"{signals}, which records no Track count; pass --mode multi:<N>")
        raise ScaffoldError(
            f"{ORCHESTRATION_MODE_KEY} is not recorded and cannot be inferred unambiguously "
            f"({signals}); pass --mode solo|multi:<N>")
    if inference == "solo":
        if not prompts["confirm"](
                f"{ORCHESTRATION_MODE_KEY} inferred as solo from {signals}; write it?", True):
            raise ScaffoldError(_MODE_NOT_CONFIRMED)
        return {"value": "solo", "source": "inferred"}
    if inference == "multi":
        answer = "multi:" + prompts["ask"](
            f"{ORCHESTRATION_MODE_KEY} inferred as multi from {signals}; "
            "how many Tracks (N)?", True)
    else:
        answer = prompts["ask"](
            f"{ORCHESTRATION_MODE_KEY} is not recorded ({signals}); solo or multi:<N>?", True)
    try:
        value = _check_orchestration_mode(answer)
    except ValueError as exc:
        raise ScaffoldError(_MODE_NOT_CONFIRMED) from exc
    return {"value": value, "source": "inferred"}


def _settle_migrate_visibility(root: Path, recorded: str | None,
                               flag: str | None) -> tuple[dict, str | None]:
    """The visibility a ``migrate`` run uses, its source and any default warning (CR-MDB-115
    §S2): an invalid ``--visibility`` refused first; a recorded value validated, used and never
    changed by a differing ``--visibility``; else the value settled as §S1 does. Raises
    :class:`ScaffoldError`."""
    if flag is not None:
        try:
            flag = _check_visibility(flag)
        except ValueError as exc:
            raise ScaffoldError(
                f"{PROJECT_VISIBILITY_KEY} (--visibility): value {flag!r} {exc}") from exc
    if recorded:
        try:
            recorded = _check_visibility(recorded)
        except ValueError as exc:
            raise ScaffoldError(
                f"{PROJECT_VISIBILITY_KEY} (.env): value {recorded!r} {exc}") from exc
        if flag is not None and flag != recorded:
            raise ScaffoldError(
                f".env records {PROJECT_VISIBILITY_KEY}={recorded}; migrate does not change a "
                f"recorded visibility: run `modelb-axi release-workflow --visibility {flag}`")
        return {"value": recorded, "source": "recorded"}, None
    return _settle_visibility(root, flag)


def _with_visibility_line(lines: list[str], value: str) -> list[str]:
    """``lines`` with ``PROJECT_VISIBILITY=<value>``: an empty key line set in place, else a
    line directly after the ``RELEASE_TARGETS`` line, else appended (CR-MDB-115 §S2)."""
    lines = list(lines)
    for idx, line in enumerate(lines):
        if _env_key(line) == PROJECT_VISIBILITY_KEY:
            lines[idx] = f"{PROJECT_VISIBILITY_KEY}={value}" + line[len(line.rstrip("\r\n")):]
            return lines
    at = next((idx + 1 for idx, line in enumerate(lines)
               if _env_key(line) == RELEASE_TARGETS_KEY), None)
    if at is None:
        if lines and not lines[-1].endswith(("\n", "\r")):
            lines[-1] += "\n"
        at = len(lines)
    eol = lines[at - 1][len(lines[at - 1].rstrip("\r\n")):] if at else "\n"
    lines.insert(at, f"{PROJECT_VISIBILITY_KEY}={value}{eol or chr(10)}")
    return lines


def _with_production_branch_line(lines: list[str], value: str) -> list[str]:
    """``lines`` with ``PRODUCTION_BRANCH=<value>`` inserted directly before the
    ``MODELB_VERSION`` line, else appended (CR-MDB-123 §S3.3): the schema's order, every other
    line kept byte for byte. An empty key line is set in place."""
    lines = list(lines)
    for idx, line in enumerate(lines):
        if _env_key(line) == PRODUCTION_BRANCH_KEY:
            lines[idx] = f"{PRODUCTION_BRANCH_KEY}={value}" + line[len(line.rstrip("\r\n")):]
            return lines
    at = next((idx for idx, line in enumerate(lines)
               if _env_key(line) == MODELB_VERSION_KEY), None)
    if at is None:
        if lines and not lines[-1].endswith(("\n", "\r")):
            lines[-1] += "\n"
        at = len(lines)
    eol = lines[at - 1][len(lines[at - 1].rstrip("\r\n")):] if at else "\n"
    lines.insert(at, f"{PRODUCTION_BRANCH_KEY}={value}{eol or chr(10)}")
    return lines


def _plan_env_repairs(root: Path, mode_flag: str | None, prompts: dict,
                      visibility_flag: str | None = None) -> dict:
    """The ``.env`` repairs of CR-MDB-082 §S6, in memory: the orchestrator key's rename
    or drop in the root and every sub-project ``.env``, the settled mode (refusal 7)
    and where it is written, and the board follow-ups of a root rename or drop. Writes
    nothing. Returns ``mode``, ``texts`` (each changed file's new text, by relative
    path), ``entries`` (renames and drops, then mode additions), ``warnings`` and
    ``board_followups``; and ``production_branch``, recorded or derived (CR-MDB-123 §S3.3)."""
    rels = [".env", *_sub_project_envs(root)]
    lines = {rel: _read_env_lines(root / rel) for rel in rels}
    renames, warnings, followups = [], [], []
    for rel in rels:
        lines[rel], entry, warning = _orchestrator_repair(rel, lines[rel])
        if entry is not None:
            renames.append(entry)
        if warning is not None:
            warnings.append(warning)
    root_orchestrator = _env_value(lines[".env"], ORCHESTRATOR_KEY)
    if renames and renames[0]["file"] == ".env":
        followups = [
            f'project-meta --set {ORCHESTRATOR_KEY}={root_orchestrator} '
            f'--agent "${ORCHESTRATOR_KEY}"',
            f'project-meta --unset {_RETIRED_ORCHESTRATOR_KEY} --agent "${ORCHESTRATOR_KEY}"',
        ]
    recorded = _env_value(lines[".env"], ORCHESTRATION_MODE_KEY)
    # CR-MDB-115 §S2: the visibility, recorded or settled (a refused flag before anything runs).
    visibility, visibility_warning = _settle_migrate_visibility(
        root, _env_value(lines[".env"], PROJECT_VISIBILITY_KEY), visibility_flag)
    mode = _settle_mode(root, recorded, root_orchestrator, mode_flag, prompts)
    additions = []
    for rel in rels:
        if _env_value(lines[rel], ORCHESTRATION_MODE_KEY) is None:
            lines[rel] = _with_mode_line(lines[rel], mode["value"])
            additions.append(_registry_entry(rel, ORCHESTRATION_MODE_KEY, "added",
                                             value=mode["value"]))
    # CR-MDB-115 §S2: a settled visibility goes to the root .env only.
    if visibility["source"] != "recorded":
        lines[".env"] = _with_visibility_line(lines[".env"], visibility["value"])
        additions.append(_registry_entry(".env", PROJECT_VISIBILITY_KEY, "added",
                                         value=visibility["value"]))
    if visibility_warning:
        warnings.append(visibility_warning)
    # CR-MDB-123 §S3.3: a missing production branch is derived as init derives it and added to
    # the root .env only; a recorded line is kept as it is.
    branch = _env_value(lines[".env"], PRODUCTION_BRANCH_KEY)
    if not branch:
        branch = production_branch(root)
        lines[".env"] = _with_production_branch_line(lines[".env"], branch)
        additions.append(_registry_entry(".env", PRODUCTION_BRANCH_KEY, "added", value=branch))
    changed = {entry["file"] for entry in renames + additions}
    return {"mode": mode, "visibility": visibility, "production_branch": branch,
            "texts": {rel: "".join(lines[rel]) for rel in rels if rel in changed},
            "entries": renames + additions, "warnings": warnings,
            "board_followups": followups}


def _migrate_registry(root: Path, home: Path, mode_flag: str | None, prompts: dict,
                      visibility_flag: str | None = None) -> dict:
    """Read and validate what ``migrate`` reads before it renders (CR-MDB-082 §S1.3,
    refusals 1–9, in that order): the project's stacks, its canonical
    ``RELEASE_TARGETS`` (``None`` when absent), the installed harness set, the settled
    mode and the ``.env`` repairs (§S6, refusal 7), the mode's hook instances and the
    hook-script store they run from (refusal 8, §S3.5), the recorded
    ``MODELB_VERSION`` (§S5) and the ``.gitignore`` block's opt-out. Every value is
    read from the files, never from the environment. Raises :class:`ScaffoldError` or
    :class:`UnknownHarnessError`; an ``OSError`` while reading propagates."""
    env_path = root / ".env"
    _refuse_linked_worktree(root, "migrate")
    if not env_path.is_file():
        raise ScaffoldError(
            f"no .env in {root}; run `modelb-axi migrate` from the root of a project "
            "scaffolded by `modelb-axi init`; a fresh clone has no .env: recreate it by "
            "hand, with the original's keys, then run migrate"
        )
    _read_env_lines(env_path)  # §S1.3: a root .env that is not UTF-8 is refused first
    schema = load_schema(PROJECT_SCHEMA_PATH)
    recorded = read_registry_value(root, schema, PROJECT_STACKS_KEY)
    if not recorded:
        raise ScaffoldError(
            f"{env_path} records no {PROJECT_STACKS_KEY}, so Model B does not govern this "
            "project; migrate cannot bring an ungoverned project in until a later Model B "
            "release"
        )
    stacks = parse_stacks(recorded)
    release_value = read_registry_value(root, schema, RELEASE_TARGETS_KEY)
    if release_value is not None:
        try:
            release_value = _check_release_targets_csv(release_value)
        except ValueError as exc:
            raise ScaffoldError(
                f"{RELEASE_TARGETS_KEY} (.env): value {release_value!r} {exc}") from exc
    harnesses, harness_source = resolve_harnesses(home, None, verb="migrate")
    # Refusal 7: the mode (§S6.3), settled before the store, whose instances depend on it.
    repairs = _plan_env_repairs(root, mode_flag, prompts, visibility_flag)
    # Refusal 8: the hook-script store, against the mode's instances (§S3.5).
    instances = _hook_instances(stacks, repairs["mode"]["value"])
    scripts_root = _hook_scripts_root(home, "migrate")
    _check_hook_scripts(scripts_root, instances, "migrate")
    tracked_renders = read_gitignore_tracked(root)
    return {"stacks": stacks, "release_targets": release_value, "harnesses": harnesses,
            "harness_source": harness_source, "tracked_renders": tracked_renders,
            "hook_instances": instances, "hook_scripts_root": scripts_root,
            "repairs": repairs,
            "from_version": read_registry_value(root, schema, MODELB_VERSION_KEY) or "unknown"}


def _cannot_read(exc: OSError) -> str:
    """The refusal of an ``OSError`` while reading, before the first write (CR-MDB-082
    §S1.3): ``cannot read <path>: <strerror>``."""
    if exc.filename is None:
        return f"cannot read: {exc}"
    return f"cannot read {exc.filename}: {exc.strerror}"


def _sorted_report(report: dict) -> dict:
    """``report`` with each file list sorted (CR-MDB-082 §S1.4)."""
    return {key: sorted(value) if key in _MIGRATE_FILE_LISTS else value
            for key, value in report.items()}


def _write_modelb_version(root: Path, from_version: str, *, dry_run: bool = False) -> list[dict]:
    """Write ``MODELB_VERSION=<__version__>`` to the root ``.env``, in place or appended
    (CR-MDB-082 §S5.3), and return its ``registry`` entry; no entry, and no write, when
    ``from_version`` is already the installed version. Equality, never an order (§S5.4).
    With ``dry_run`` the entry is returned and nothing is written (§S2.2)."""
    if from_version == __version__:
        return []
    if not dry_run:
        _set_env_value(root / ".env", MODELB_VERSION_KEY, __version__)
    return [_registry_entry(".env", MODELB_VERSION_KEY, "set", from_=from_version,
                            to=__version__)]


def run_migrate(args: argparse.Namespace, home: Path, *, confirm, ask) -> int:
    """Entry for the ``migrate`` subcommand (CR-MDB-082 §S1): bring the governed project
    in the current directory, or ``--target``, up to the installed Model B. Every read,
    validation and render happens in memory before the first write; then the ``.env``
    repairs (§S6), the renders ``agents`` makes (§S4.1), the hook wiring (§S3), the
    release workflow when ``RELEASE_TARGETS`` is recorded (§S4.3), the ``.gitignore``
    block, the test declaration (CR-MDB-099 §S6), the trust step and ``MODELB_VERSION``
    (§S5) are written, in that order.
    ``confirm`` and ``ask`` are ``cli``'s prompt seams, called only when the run is
    interactive (§S1.1). Offline: no Crucible client, and git only to read. Emits one
    AXI envelope (verb ``migrate``); exit 2 on a refusal, 3 on an I/O error during the
    writes."""
    print("modelb-axi: migrate — bring the project up to the installed Model B",
          file=sys.stderr)
    target = getattr(args, "target", None)
    root = Path(target).absolute() if target else Path.cwd()
    force_managed = bool(getattr(args, "force_managed", False))
    dry_run = bool(getattr(args, "dry_run", False))
    # §S1.1/§S2.4: interactive means no --yes, no --dry-run, and stdin a TTY.
    interactive = (not getattr(args, "yes", False) and not dry_run and sys.stdin.isatty())
    prompts = {"interactive": interactive, "confirm": confirm, "ask": ask}
    try:
        try:
            registry = _migrate_registry(root, home, getattr(args, "mode", None), prompts,
                                         getattr(args, "visibility", None))
            stacks, harnesses = registry["stacks"], registry["harnesses"]
            renders = _prerender_agents_renders(home, stacks, harnesses)
            release_texts = None
            if registry["release_targets"] is not None:
                targets = _release_targets(registry["release_targets"])
                try:
                    release_texts = workflows.render(
                        stacks, targets, _workflow_sources(home),
                        visibility=registry["repairs"]["visibility"]["value"],
                        production_branch=registry["repairs"]["production_branch"])
                except (OSError, ValueError) as exc:
                    raise ScaffoldError(
                        f"the release workflow cannot be rendered: {exc}") from exc
            try:
                hook_texts = _render_hook_files(
                    registry["hook_instances"], harnesses, registry["hook_scripts_root"])
            except ValueError as exc:  # refusal 10: a schema-invalid instance
                raise ScaffoldError(str(exc)) from exc
            # CR-MDB-099 §S6.1: the test declaration is read, detected, validated, rendered
            # and asked about before the first write.
            declared = _migrate_declaration(root, stacks, prompts)
        except OSError as exc:
            raise ScaffoldError(_cannot_read(exc)) from exc
    except (ScaffoldError, UnknownHarnessError) as exc:
        print(f"modelb-axi: error: {exc}", file=sys.stderr)
        print(envelope("migrate", False, warnings=[str(exc)], project=str(root)))
        return 2

    print(f"  harnesses ({registry['harness_source']}): {', '.join(harnesses)}",
          file=sys.stderr)
    print(f"  stacks: {', '.join(stacks)}", file=sys.stderr)
    tracked_renders = registry["tracked_renders"]
    repairs = registry["repairs"]
    from_version = registry["from_version"]
    report: dict = {"adopted": [], "removed": []}
    # §S1.4: the .env files written so far, so a failed write reports their repairs.
    repaired: set[str] = set(repairs["texts"]) if dry_run else set()
    # CR-MDB-099 §S6.5: the declaration's files written so far, for a failed write's envelope.
    declared_written: list[str] = []
    try:
        # CR-MDB-082 §S1.6: the .env repairs (§S6) come first; §S2: a dry run plans them.
        if not dry_run:
            for rel, text in repairs["texts"].items():
                atomic_write(root / rel, text.encode("utf-8"))
                repaired.add(rel)
        _place_agents_renders(root, stacks, harnesses, renders, force_managed, report,
                              dry_run=dry_run)
        # CR-MDB-082 §S1.6: the hook wiring (§S3).
        _place_hook_files(root, hook_texts, force_managed, report, dry_run=dry_run)
        if release_texts is not None:
            _place_release_files(root, release_texts, force_managed, report, dry_run=dry_run)
        gitignore = apply_gitignore_block(root, tracked_renders, dry_run=dry_run)
        tracked_ignored = _tracked_ignored(
            root, tracked_renders, planned=dry_run and gitignore["action"] != "unchanged")
        # CR-MDB-099 §S6.1/§S4.3: the declaration-scoped edits, after the .gitignore block
        # and before the trust step; a dry run plans them.
        if not dry_run:
            for rel, text in declared["texts"].items():
                atomic_write(root / rel, text.encode("utf-8"))
                declared_written.append(rel)
    except (OSError, ScaffoldError) as exc:
        print(f"modelb-axi: error: {exc}", file=sys.stderr)
        failed_fields = {key: {**value, "written": declared_written}
                         for key, value in declared["fields"].items()}
        print(envelope("migrate", False, warnings=[str(exc)], project=str(root),
                       **_sorted_report(report), **failed_fields,
                       registry=[e for e in repairs["entries"] if e["file"] in repaired],
                       board_followups=(repairs["board_followups"]
                                        if ".env" in repaired else [])))
        return 3

    warnings = list(repairs["warnings"])
    warnings += _no_emitter_warnings(harnesses)
    stale = frozenset(rel for rel in report["skipped"]
                      if rel not in hook_texts and _is_hook_file(rel))
    warnings += _ownership_warnings(report["skipped"], report["unmanaged"], stale)
    trust_fields = _pi_trust_fields(root, harnesses, force_managed, warnings,
                                    dry_run=dry_run)
    # CR-MDB-082 §S1.6: MODELB_VERSION (§S5) is written last, after the trust step.
    entries = list(repairs["entries"])
    try:
        entries += _write_modelb_version(root, from_version, dry_run=dry_run)
    except OSError as exc:
        print(f"modelb-axi: error: {exc}", file=sys.stderr)
        print(envelope("migrate", False, warnings=[str(exc)], project=str(root),
                       **_sorted_report(report), registry=entries,
                       board_followups=repairs["board_followups"], **declared["fields"]))
        return 3
    warnings += _no_definitions_warnings(report)
    warnings += declared["warnings"]
    # CR-MDB-139 item 3: an opt-out the project's own lines undo.
    warnings += gitignore.get("warnings", [])
    if release_texts is None:
        warnings.append(_NO_RELEASE_TARGETS_WARNING)
    for message in warnings:
        print(f"modelb-axi: warning: {message}", file=sys.stderr)
    for line in _gitignore_advice(gitignore, tracked_ignored):
        print(f"modelb-axi: note: {line}", file=sys.stderr)
    for command in repairs["board_followups"]:
        print("modelb-axi: note: the board still mirrors the old orchestrator key; after "
              f"bootstrap registers, run with the project's Crucible client: {command}",
              file=sys.stderr)
    print(envelope(
        "migrate", True,
        warnings=warnings,
        project=str(root),
        stacks=stacks,
        harnesses=harnesses,
        harness_source=registry["harness_source"],
        force_managed=force_managed,
        dry_run=dry_run,
        from_version=from_version,
        to_version=__version__,
        mode=repairs["mode"],
        visibility=repairs["visibility"],
        **_sorted_report(report),
        registry=entries,
        release_workflow="rendered" if release_texts is not None else "no RELEASE_TARGETS",
        **trust_fields,
        gitignore=gitignore,
        tracked_ignored=tracked_ignored,
        board_followups=repairs["board_followups"],
        **declared["fields"],
    ))
    return 0


# ------------------------------------------------------------ release-check (CR-MDB-071 §S5) ----

#: The three areas and three states of a ``release-check`` item.
_AREA_LOCAL, _AREA_GITHUB, _AREA_REGISTRY = "local", "github", "registry"
_READY, _MISSING, _UNKNOWN = "ready", "missing", "unknown"
#: What a stale or absent rendered file's detail tells the user to run.
_RERENDER = "run `modelb-axi release-workflow`"
#: Each stack's release prerequisite and each target's: ``(project-relative path, kind)``, the
#: kind ``dir``, ``file`` or ``exec`` (an executable file). Two owners of one path check it once.
_STACK_PREREQUISITES: dict[str, tuple[str, str]] = {
    "python": ("tests/", "dir"), "bun": ("bun.lock", "file"), "rust": ("Cargo.lock", "file"),
    "quarkus": ("mvnw", "exec"), "java": ("mvnw", "exec"),
    "arduino": (".github/scripts/ci-test", "exec"),
}
_TARGET_PREREQUISITES: dict[str, tuple[str, str]] = {
    "maven-central": ("mvnw", "exec"),
    "github-assets": (".github/scripts/build-assets", "exec"),
}
#: The stacks whose test job builds a target; a target not listed needs no particular stack.
_TARGET_BUILDERS: dict[str, tuple[str, ...]] = {
    "crates": ("rust",), "maven-central": ("java", "quarkus"),
}
#: Each target's GitHub environments, as its rendered jobs name them.
_TARGET_ENVIRONMENTS: dict[str, tuple[str, ...]] = {
    "pypi": ("pypi", "testpypi"), "npm": ("npm",), "crates": ("crates",),
    "maven-central": ("maven-central",),
}
#: The rehearsal's environment and the branch patterns it must admit (compared, never evaluated).
_REHEARSAL_ENVIRONMENT = "testpypi"
_REHEARSAL_BRANCHES = ("release/**", "hotfix/**")
#: The secret every rendered workflow's ``create-release`` job needs.
_RELEASE_PAT = "RELEASE_PAT"
#: First-publish tokens: absent, they are unknown (a trusted publisher replaces them).
_NPM_TOKEN = "NPM_TOKEN"
_FIRST_PUBLISH_TOKENS = frozenset({_NPM_TOKEN, "CARGO_REGISTRY_TOKEN"})
_SECRET_REF = re.compile(r"secrets\.([A-Z][A-Z0-9_]*)")
_SECRETS_SCOPE = "organisation and environment secrets are not read"
#: The three origin forms, each with an optional user and port, ending in ``.git``, ``/`` or
#: neither: ``https://github.com/o/r``, the scp-like ``[user@]host:o/r`` and
#: ``ssh://[user@]host[:port]/o/r``; the one origin-URL parser. An SSH host never starts with
#: ``-``, so it never reaches ``ssh`` as an option (CR-MDB-104 §S3.1).
_GITHUB_ORIGIN = re.compile(
    r"(?:https://github\.com/"
    r"|ssh://(?:[^@/:\s]+@)?(?P<ssh_host>(?!-)[A-Za-z0-9._-]+)(?::[0-9]+)?/"
    r"|(?:[^@/:\s]+@)?(?P<scp_host>(?!-)[A-Za-z0-9._-]+):)"
    r"(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+?)(?:\.git)?/?")
_UNRELEASED = re.compile(r"^##[ \t]*\[Unreleased\]", re.M)
_SUBPROCESS_TIMEOUT = 60


def _check_item(area: str, item: str, state: str, detail: str) -> dict:
    return {"area": area, "item": item, "state": state, "detail": detail}


def _no_env_refusal(root: Path, verb: str) -> str:
    """The refusal of a directory holding no ``.env``, naming where to run ``verb`` from: the
    nearest enclosing directory holding one, when there is one."""
    holder = next((p for p in root.parents if (p / ".env").is_file()), None)
    where = (f"run it from {holder}" if holder is not None
             else "run it from the project's root, the directory holding .env")
    return f"no .env in {root}; `modelb-axi {verb}` reads the project's .env: {where}"


def _ssh_hostname(host: str) -> tuple[str | None, str]:
    """``(hostname or None, why not)``: the ``hostname`` line ``ssh -G -- <host>`` prints on
    stdout, run with its stdin closed (CR-MDB-104 §S3.2-3)."""
    try:
        result = subprocess.run(
            ["ssh", "-G", "--", host], capture_output=True, text=True,
            timeout=_SUBPROCESS_TIMEOUT, stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        return None, f"the origin's SSH host {host} cannot be resolved: ssh is not on PATH"
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, f"`ssh -G -- {host}` failed ({exc})"
    if result.returncode != 0:
        return None, f"`ssh -G -- {host}` exited {result.returncode}"
    for line in result.stdout.splitlines():
        key, _, value = line.strip().partition(" ")
        if key.lower() == "hostname" and value.strip():
            return value.strip(), ""
    return None, f"`ssh -G -- {host}` printed no hostname"


#: CR-MDB-104 §S4.3 — the npm states of the package an ``npm`` target publishes; a third,
#: *cannot tell*, is ``None`` with a why.
_NPM_NOT_YET_PUBLISHED, _NPM_PUBLISHED = "not yet published", "published"
_NPM_ERROR_CODE = re.compile(r"\bcode (\S+)")


def _npm_state(directory: Path) -> tuple[str | None, str]:
    """``(npm state or None, why not)`` of the package ``<directory>/package.json`` names:
    ``npm view <name> version`` run once in ``directory`` (so a project ``.npmrc`` applies),
    through the ``npm`` on ``PATH``, stdin closed (CR-MDB-104 §S4.3). A nonzero exit with
    ``code E404`` on stderr is *not yet published*, exit 0 with a version *published*; anything
    else is ``None``, cannot tell, with why. A name starting with ``-`` is never passed to npm,
    which would read it as an option: cannot tell."""
    manifest = directory / "package.json"
    try:
        document = json.loads(manifest.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, "package.json is absent, so the package name is unknown"
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        return None, f"package.json cannot be read ({exc})"
    name = document.get("name") if isinstance(document, dict) else None
    if not isinstance(name, str) or not name.strip():
        return None, "package.json names no package"
    if name.startswith("-"):
        return None, f"package.json names {name}, which starts with - and is not passed to npm"
    call = f"`npm view {name} version`"
    npm = shutil.which("npm")
    if npm is None:
        return None, "npm is not on PATH"
    try:
        result = subprocess.run(
            [npm, "view", name, "version"], cwd=str(directory), capture_output=True, text=True,
            timeout=_SUBPROCESS_TIMEOUT, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return None, f"{call} timed out"
    except OSError as exc:
        return None, f"{call} failed ({exc})"
    code = _NPM_ERROR_CODE.search(result.stderr)
    if result.returncode != 0:
        if code is not None and code.group(1) == "E404":
            return _NPM_NOT_YET_PUBLISHED, ""
        return None, (f"{call} exited {result.returncode}"
                      + (f" with code {code.group(1)}" if code is not None else ""))
    if not result.stdout.strip():
        return None, f"{call} printed no version"
    return _NPM_PUBLISHED, ""


def _npm_state_phrase(npm: tuple[str | None, str]) -> str:
    """The npm state as an unreadable secrets list's ``NPM_TOKEN`` detail names it
    (CR-MDB-104 §S4.3)."""
    state, why = npm
    if state == _NPM_NOT_YET_PUBLISHED:
        return "npm: the package is not yet published, so its first publish needs NPM_TOKEN"
    if state == _NPM_PUBLISHED:
        return "npm: the package is published, so its trusted publisher publishes"
    return f"npm not read: {why}"


def _github_repository(url: str) -> tuple[tuple[str, str] | None, str]:
    """``((owner, repository) or None, why not)`` of an origin URL in one of the three forms
    (``https://github.com/o/r``, scp-like ``[user@]host:o/r``, ``ssh://[user@]host[:port]/o/r``,
    each ending in ``.git``, ``/`` or neither) (CR-MDB-071 §S5). An SSH host other than
    ``github.com`` is GitHub's when ``ssh -G`` resolves it to ``github.com``, compared
    case-insensitively (CR-MDB-104 §S3); any other URL is not GitHub's."""
    match = _GITHUB_ORIGIN.fullmatch(url.strip())
    if match is None:
        return None, "the origin remote is not on github.com; GitHub not read"
    repository = (match.group("owner"), match.group("repo"))
    host = match.group("ssh_host") or match.group("scp_host")
    if host is None or host == "github.com":
        return repository, ""
    hostname, why = _ssh_hostname(host)
    if hostname is None:
        return None, f"{why}; GitHub not read"
    if hostname.lower() != "github.com":
        return None, (f"the origin's SSH host {host} resolves to {hostname}, not github.com; "
                      "GitHub not read")
    return repository, ""


def _origin_repository(root: Path) -> tuple[tuple[str, str] | None, str]:
    """``(repository or None, why not)`` from ``git remote get-url origin`` in ``root``; an SSH
    host alias is resolved through ``ssh -G`` (CR-MDB-104 §S3)."""
    try:
        result = subprocess.run(
            ["git", "remote", "get-url", "origin"], cwd=str(root), capture_output=True,
            text=True, timeout=_SUBPROCESS_TIMEOUT, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, f"`git remote get-url origin` failed ({exc}); GitHub not read"
    if result.returncode != 0:
        return None, "no origin remote; GitHub not read"
    return _github_repository(result.stdout)


#: CR-MDB-115 §S1: ``gh repo view``'s visibility answers, mapped to a ``PROJECT_VISIBILITY``.
_GH_VISIBILITIES = {"PUBLIC": "public", "PRIVATE": "private", "INTERNAL": "private"}
#: CR-MDB-115 §S1: the prefix of the warning a value settled by default carries.
_VISIBILITY_DEFAULT_WARNING = f"{PROJECT_VISIBILITY_KEY} is private by default: "


def _gh_visibility(root: Path, repository: tuple[str, str]) -> tuple[str | None, str]:
    """``(public or private, "")`` from ``gh repo view <owner>/<repo> --json visibility`` run
    in ``root``, or ``(None, why not)``: no ``gh``, a failed run or any other answer
    (CR-MDB-115 §S1)."""
    name = f"{repository[0]}/{repository[1]}"
    call = f"`gh repo view {name} --json visibility`"
    gh = shutil.which("gh")
    if gh is None:
        return None, "gh is not on PATH"
    try:
        result = subprocess.run(
            [gh, "repo", "view", name, "--json", "visibility"], cwd=str(root),
            capture_output=True, text=True, timeout=_SUBPROCESS_TIMEOUT,
            stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return None, f"{call} timed out"
    except OSError as exc:
        return None, f"{call} failed ({exc})"
    if result.returncode != 0:
        return None, f"{call} exited {result.returncode}"
    try:
        document = json.loads(result.stdout)
    except ValueError:
        return None, f"{call} printed unparseable output"
    answer = document.get("visibility") if isinstance(document, dict) else None
    value = _GH_VISIBILITIES.get(answer) if isinstance(answer, str) else None
    if value is None:
        return None, f"{call} printed no PUBLIC, PRIVATE or INTERNAL visibility"
    return value, ""


def _settle_visibility(root: Path, flag: str | None) -> tuple[dict, str | None]:
    """``({"value", "source"}, warning or None)`` of the project at ``root`` (CR-MDB-115 §S1):
    ``flag`` (source ``flag``, unvalidated: the validate rule checks it), else ``gh`` for a
    GitHub origin (source ``gh``), else ``private`` (source ``default``). ``gh`` is not run
    without a GitHub origin; a default reached past one carries a warning naming why. A given
    empty ``flag`` is a value too, so the rule refuses it."""
    if flag is not None:
        return {"value": flag, "source": "flag"}, None
    default = {"value": _DEFAULT_VISIBILITY, "source": "default"}
    if not root.is_dir():
        return default, None
    repository, _why = _origin_repository(root)
    if repository is None:
        return default, None
    value, why = _gh_visibility(root, repository)
    if value is None:
        return default, _VISIBILITY_DEFAULT_WARNING + why
    return {"value": value, "source": "gh"}, None


def _json_documents(text: str) -> list:
    """Every JSON document in ``text`` (``gh api --paginate`` prints one per page). Raises
    ``ValueError`` when there is none or one does not parse."""
    decoder, documents, index = json.JSONDecoder(), [], 0
    while True:
        while index < len(text) and text[index].isspace():
            index += 1
        if index == len(text):
            break
        document, index = decoder.raw_decode(text, index)
        documents.append(document)
    if not documents:
        raise ValueError("no JSON document")
    return documents


def _listed(documents: list, key: str) -> list[dict]:
    """The ``key`` list of every page, joined. Raises ``ValueError`` on another shape."""
    entries: list[dict] = []
    for document in documents:
        page = document.get(key) if isinstance(document, dict) else None
        if not isinstance(page, list) or not all(isinstance(e, dict) for e in page):
            raise ValueError(f"no {key!r} list")
        entries.extend(page)
    return entries


def _gh_list(gh: str | None, path: str, key: str, root: Path) -> tuple[list[dict] | None, str]:
    """``(entries, "")`` of ``gh api --method GET --paginate <path>``'s ``key`` list, or
    ``(None, error)``: no ``gh``, a failed run (its stderr) or unparseable output."""
    if gh is None:
        return None, "gh is not on PATH: install GitHub CLI and run `gh auth login`"
    try:
        result = subprocess.run(
            [gh, "api", "--method", "GET", "--paginate", path], cwd=str(root),
            capture_output=True, text=True, timeout=_SUBPROCESS_TIMEOUT,
            stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, f"gh api {path}: {exc}"
    if result.returncode != 0:
        error = " ".join(result.stderr.split()) or f"exit {result.returncode}"
        return None, f"gh api {path} failed: {error}"
    try:
        return _listed(_json_documents(result.stdout), key), ""
    except ValueError as exc:
        return None, f"gh api {path}: unparseable output ({exc})"


def _environment_item(gh: str | None, base: str, name: str, environment: dict | None,
                      root: Path) -> dict:
    """One environment's item: present, and admitting the version tags (a publish environment)
    or the release and hotfix branches (the rehearsal's). Patterns are compared, not evaluated."""
    item = f"environment {name}"
    if environment is None:
        return _check_item(_AREA_GITHUB, item, _MISSING,
                           f"create the {name} environment in the repository settings")
    rehearsal = name == _REHEARSAL_ENVIRONMENT
    admits = ("the release and hotfix branches" if rehearsal else "the version tags")
    policy = environment.get("deployment_branch_policy")
    if policy is None:
        return _check_item(_AREA_GITHUB, item, _READY,
                           "no deployment-branch policy: every branch and tag is admitted")
    if not isinstance(policy, dict):
        return _check_item(_AREA_GITHUB, item, _UNKNOWN,
                           f"unparseable deployment_branch_policy: {policy!r}")
    if policy.get("protected_branches"):
        return _check_item(_AREA_GITHUB, item, _MISSING,
                           f"admits protected branches only, not {admits}")
    path = f"{base}/environments/{name}/deployment-branch-policies"
    policies, error = _gh_list(gh, path, "branch_policies", root)
    if policies is None:
        return _check_item(_AREA_GITHUB, item, _UNKNOWN, error)
    patterns = [(str(p.get("type") or "branch"), str(p.get("name", ""))) for p in policies]
    if rehearsal:
        branches = {pattern for kind, pattern in patterns if kind == "branch"}
        absent = [b for b in _REHEARSAL_BRANCHES if b not in branches]
        if absent:
            return _check_item(_AREA_GITHUB, item, _MISSING,
                               f"add the branch policies {', '.join(absent)} so it admits "
                               f"{admits} (patterns compared, not evaluated)")
        return _check_item(_AREA_GITHUB, item, _READY,
                           f"branch policies {', '.join(_REHEARSAL_BRANCHES)} admit {admits}")
    tags = [pattern for kind, pattern in patterns if kind == "tag"]
    if not tags:
        return _check_item(_AREA_GITHUB, item, _MISSING,
                           f"no tag policy: add one admitting {admits}")
    return _check_item(_AREA_GITHUB, item, _READY,
                       f"tag policies (not evaluated): {', '.join(tags)}")


def _unreadable_secret_item(secret: str, reason: str,
                            npm: tuple[str | None, str] | None) -> dict:
    """A secret's item when the secrets list cannot be read: ``unknown`` with ``reason``; the
    ``NPM_TOKEN`` detail adds the npm state (CR-MDB-104 §S4.3)."""
    detail = f"{reason}; {_SECRETS_SCOPE}"
    if secret == _NPM_TOKEN and npm is not None:
        detail = f"{detail}; {_npm_state_phrase(npm)}"
    return _check_item(_AREA_GITHUB, f"secret {secret}", _UNKNOWN, detail)


def _npm_token_item(present: bool, npm: tuple[str | None, str]) -> dict:
    """``secret NPM_TOKEN`` from a readable secrets list, following the npm state
    (CR-MDB-104 §S4.3): not yet published, the first publish needs it (``missing`` without it);
    published, the trusted publisher publishes (with it, a note to revoke and delete it); cannot
    tell, as for any first-publish token, naming why."""
    item = f"secret {_NPM_TOKEN}"
    state, why = npm
    if state == _NPM_NOT_YET_PUBLISHED:
        return (_check_item(_AREA_GITHUB, item, _READY,
                            "a repository secret: the package is not yet published, and its "
                            f"first publish needs it; {_SECRETS_SCOPE}") if present
                else _check_item(_AREA_GITHUB, item, _MISSING,
                                 "not a repository secret: the package is not yet published, "
                                 f"and its first publish needs it; add the repository secret "
                                 f"{_NPM_TOKEN}; {_SECRETS_SCOPE}"))
    if state == _NPM_PUBLISHED:
        return (_check_item(_AREA_GITHUB, item, _READY,
                            "a repository secret, but the package is published: revoke the "
                            "token on npm and delete the secret; the trusted publisher "
                            f"publishes; {_SECRETS_SCOPE}") if present
                else _check_item(_AREA_GITHUB, item, _READY,
                                 "not a repository secret: the package is published, so its "
                                 f"trusted publisher publishes; {_SECRETS_SCOPE}"))
    return (_check_item(_AREA_GITHUB, item, _READY,
                        f"a repository secret; npm not read: {why}; {_SECRETS_SCOPE}") if present
            else _check_item(_AREA_GITHUB, item, _UNKNOWN,
                             "not a repository secret: needed only for the first publish, not "
                             f"once the trusted publisher exists; npm not read: {why}; "
                             f"{_SECRETS_SCOPE}"))


def _github_check_items(root: Path, names: list[str], secrets: list[str],
                        repository: tuple[str, str] | None, why: str,
                        npm: tuple[str | None, str] | None = None) -> list[dict]:
    """Each target's environment and each repository secret the rendered jobs name;
    ``secret NPM_TOKEN`` follows ``npm``, the npm state (CR-MDB-104 §S4.3)."""
    environments = [env for name in names for env in _TARGET_ENVIRONMENTS.get(name, ())]
    if repository is None:
        return ([_check_item(_AREA_GITHUB, f"environment {env}", _UNKNOWN, why)
                 for env in environments]
                + [_unreadable_secret_item(secret, why, npm) for secret in secrets])
    base = f"repos/{repository[0]}/{repository[1]}"
    gh = shutil.which("gh")
    items: list[dict] = []
    if environments:
        listed, error = _gh_list(gh, f"{base}/environments", "environments", root)
        by_name = ({str(e.get("name")): e for e in listed} if listed is not None else None)
        for env in environments:
            items.append(_check_item(_AREA_GITHUB, f"environment {env}", _UNKNOWN, error)
                         if by_name is None
                         else _environment_item(gh, base, env, by_name.get(env), root))
    listed, error = _gh_list(gh, f"{base}/actions/secrets", "secrets", root)
    present = {str(s.get("name")) for s in listed} if listed is not None else None
    for secret in secrets:
        item = f"secret {secret}"
        if present is None:
            items.append(_unreadable_secret_item(secret, error, npm))
        elif secret == _NPM_TOKEN and npm is not None:
            items.append(_npm_token_item(secret in present, npm))
        elif secret in present:
            items.append(_check_item(_AREA_GITHUB, item, _READY,
                                     f"a repository secret; {_SECRETS_SCOPE}"))
        elif secret in _FIRST_PUBLISH_TOKENS:
            items.append(_check_item(
                _AREA_GITHUB, item, _UNKNOWN,
                "not a repository secret: needed only for the first publish, not once the "
                f"trusted publisher exists; {_SECRETS_SCOPE}"))
        else:
            items.append(_check_item(_AREA_GITHUB, item, _MISSING,
                                     f"add the repository secret {secret}; {_SECRETS_SCOPE}"))
    return items


def _registry_check_items(names: list[str], repository: tuple[str, str] | None,
                          npm: tuple[str | None, str] | None = None) -> list[dict]:
    """Each target's registry publisher: never read, so ``unknown``, naming the fields to check.
    npm's names the two-day window before the release's publish, the direct-publish tick and the
    two-factor end state, and follows ``npm``, the npm state (CR-MDB-104 §S4.3)."""
    where = (f"owner {repository[0]}, repository {repository[1]}" if repository is not None
             else "this repository's owner and name")

    def publisher(registry: str, environment: str) -> str:
        return (f"not read; check on {registry}: {where}, workflow release.yml, "
                f"environment {environment}")
    publishers: dict[str, list[tuple[str, str]]] = {
        "pypi": [("PyPI trusted publisher", publisher("PyPI", "pypi")),
                 ("TestPyPI trusted publisher", publisher("TestPyPI", "testpypi"))],
        "npm": [("npm trusted publisher", publisher("npmjs.com (the package's settings)",
                                                    "npm") + _npm_publisher_note(npm))],
        "crates": [("crates.io trusted publisher",
                    publisher("crates.io (the crate's settings)", "crates"))],
        "maven-central": [("Central Portal namespace", (
            "not read; check on the Central Portal: the namespace (the POM's groupId) is "
            "verified, the user token behind MAVEN_CENTRAL_USERNAME and MAVEN_CENTRAL_PASSWORD "
            "is live, and the public key of MAVEN_GPG_PRIVATE_KEY is on a public keyserver"))],
    }
    return [_check_item(_AREA_REGISTRY, item, _UNKNOWN, detail)
            for name in names for item, detail in publishers.get(name, [])]


def _npm_publisher_note(npm: tuple[str | None, str] | None) -> str:
    """What the npm trusted publisher's detail adds to the fields (CR-MDB-104 §S4.3)."""
    note = ("; add it within the two days before the next release's publish, with \"publish "
            "directly with `npm publish`\" ticked (the job stays `npm publish`); then set the "
            "package to require two-factor authentication and disallow tokens")
    state, why = npm if npm is not None else (None, "")
    if state == _NPM_NOT_YET_PUBLISHED:
        note += ("; npm takes a trusted publisher only for a published package, so it comes "
                 "after the first publish")
    elif state is None and why:
        note += f"; npm not read: {why}"
    return note


def _rendered_file_item(root: Path, rel: str, text: str) -> dict:
    """A rendered file against the render for the current ``.env``."""
    path = root / rel
    if not path.is_file():
        return _check_item(_AREA_LOCAL, rel, _MISSING, f"absent; {_RERENDER}")
    current = path.read_bytes().decode("utf-8", errors="replace")
    if current == text:
        return _check_item(_AREA_LOCAL, rel, _READY, "equals the render for the current .env")
    state = workflows.ownership_state(current)
    if state == agents.OWNED_HAND_MODIFIED:
        return _check_item(_AREA_LOCAL, rel, _READY,
                           "note: hand-modified (its marker digest does not match), so not "
                           "compared with the render; `modelb-axi release-workflow` skips it "
                           "unless --force-managed")
    if state == agents.NOT_OWNED:
        return _check_item(_AREA_LOCAL, rel, _MISSING,
                           f"carries no Model B marker; move it aside and {_RERENDER}")
    return _check_item(_AREA_LOCAL, rel, _MISSING,
                       f"differs from the render for the current .env; {_RERENDER}")


def _version_item(root: Path, target: str) -> dict:
    """A versioned target's version, read by the project's own rendered ``stamp_version.py``."""
    item = f"version {target}"
    if not (root / workflows.STAMP_SCRIPT).is_file():
        return _check_item(_AREA_LOCAL, item, _UNKNOWN,
                           f"{workflows.STAMP_SCRIPT} is absent; {_RERENDER}")
    environment = dict(os.environ)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        result = subprocess.run(
            [sys.executable or "python3", workflows.STAMP_SCRIPT, "read", target],
            cwd=str(root), env=environment, capture_output=True, text=True,
            timeout=_SUBPROCESS_TIMEOUT, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return _check_item(_AREA_LOCAL, item, _UNKNOWN, f"{workflows.STAMP_SCRIPT}: {exc}")
    if result.returncode != 0:
        return _check_item(_AREA_LOCAL, item, _MISSING,
                           result.stderr.strip() or f"exit {result.returncode}")
    version = result.stdout.strip().rpartition("\t")[2]
    return _check_item(_AREA_LOCAL, item, _READY,
                       f"{version} (read by {workflows.STAMP_SCRIPT})")


def _prerequisite_items(root: Path, stacks: list[str], names: list[str]) -> list[dict]:
    """Each stack's and target's prerequisite, each path once."""
    owners: dict[str, tuple[str, list[str]]] = {}
    for owner, (rel, kind) in ([(f"the {s} stack", _STACK_PREREQUISITES[s])
                                for s in stacks if s in _STACK_PREREQUISITES]
                               + [(f"the {n} target", _TARGET_PREREQUISITES[n])
                                  for n in names if n in _TARGET_PREREQUISITES]):
        owners.setdefault(rel, (kind, []))[1].append(owner)
    items = []
    for rel, (kind, needers) in owners.items():
        path, needed = root / rel, f"needed by {' and '.join(needers)}"
        if kind == "dir":
            present = path.is_dir()
        else:
            present = path.is_file()
        if not present:
            items.append(_check_item(_AREA_LOCAL, f"prerequisite {rel}", _MISSING,
                                     f"absent; {needed}"))
        elif kind == "exec" and not os.access(path, os.X_OK):
            items.append(_check_item(_AREA_LOCAL, f"prerequisite {rel}", _MISSING,
                                     f"not executable (chmod +x); {needed}"))
        else:
            items.append(_check_item(_AREA_LOCAL, f"prerequisite {rel}", _READY, needed))
    return items


def _global_policy_items() -> list[dict]:
    """CR-MDB-095 §S1.6: where no-mistakes runs with agent ``pi``, one ``local``
    item per ``global-policy`` row, probed live (the installer's own probe, read-only):
    ``ready`` for ``detected``, ``missing`` for ``absent`` (a gate under that policy
    cannot finish), ``unknown`` otherwise. Elsewhere, no item."""
    rows = [r for r in requirements.REQUIREMENTS if r.get("probe") == "global-policy"]
    if not rows or not no_mistakes_runs_with_pi():
        return []
    verdict = probe_global_policy()
    items = []
    for row in rows:
        if verdict == DETECTED:
            items.append(_check_item(_AREA_LOCAL, row["id"], _READY,
                                     "the global permission policy allows no_mistakes_output"))
        elif verdict == ABSENT:
            items.append(_check_item(_AREA_LOCAL, row["id"], _MISSING,
                                     f"the global permission policy does not allow "
                                     f"no_mistakes_output: {row['remediation']}"))
        else:
            items.append(_check_item(_AREA_LOCAL, row["id"], _UNKNOWN,
                                     f"the global permission policy could not be judged; "
                                     f"{row['remediation']}"))
    return items


def _package_repository(directory: Path) -> tuple[str | None, str]:
    """``(repository URL or None, why not)`` from ``<directory>/package.json``'s ``repository``:
    a string, or an object's ``url``, with a ``git+`` prefix and a ``.git`` suffix dropped
    (CR-MDB-127 §S2). The why not completes a sentence whose subject is the file."""
    try:
        document = json.loads((directory / "package.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, "is absent"
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        return None, f"cannot be read ({exc})"
    repository = document.get("repository") if isinstance(document, dict) else None
    if isinstance(repository, dict):
        repository = repository.get("url")
    if not isinstance(repository, str) or not repository.strip():
        return None, "names no repository URL"
    return repository.strip().removeprefix("git+").removesuffix(".git"), ""


def _repository_url_items(root: Path, parsed: list[tuple[str, str]],
                          repository: tuple[str, str] | None, why: str) -> list[dict]:
    """One item per ``npm`` target: its ``package.json``'s repository URL against the origin's
    GitHub repository URL, which npm provenance requires it to match (CR-MDB-127 §S2). Matching
    is ready; absent or different is missing; an origin that is not a GitHub repository is
    unknown."""
    items = []
    for name, directory in parsed:
        if name != "npm":
            continue
        item = f"npm:{directory} repository"
        manifest = (PurePosixPath(directory) / "package.json").as_posix()
        if repository is None:
            items.append(_check_item(
                _AREA_LOCAL, item, _UNKNOWN,
                f"{why}; check by hand that {manifest}'s repository URL is the GitHub repository "
                "that publishes it, or npm provenance refuses the publish"))
            continue
        expected = f"https://github.com/{repository[0]}/{repository[1]}"
        url, problem = _package_repository(root / directory)
        if url == expected:
            items.append(_check_item(_AREA_LOCAL, item, _READY,
                                     f"{manifest}'s repository is {expected}"))
            continue
        found = (f"{manifest} {problem}" if problem
                 else f"{manifest}'s repository is {url}")
        items.append(_check_item(
            _AREA_LOCAL, item, _MISSING,
            f"{found}; set its repository URL to {expected}, or npm provenance refuses the "
            "publish"))
    return items


def _local_check_items(root: Path, stacks: list[str], parsed: list[tuple[str, str]],
                       texts: dict[str, str]) -> list[dict]:
    """The rendered files, the versions, the prerequisites, the test jobs and the changelog."""
    names = [name for name, _directory in parsed]
    items = [_rendered_file_item(root, rel, text) for rel, text in texts.items()]
    items += [_version_item(root, f"{name}:{directory}") for name, directory in parsed
              if name in workflows._VERSIONED]
    items += _prerequisite_items(root, stacks, names)
    items += _global_policy_items()
    for name in names:
        builders = _TARGET_BUILDERS.get(name)
        if builders is None:
            continue
        building = [stack for stack in stacks if stack in builders]
        items.append(
            _check_item(_AREA_LOCAL, f"test job for {name}", _READY,
                        f"built by the {building[0]} stack's test job") if building
            else _check_item(_AREA_LOCAL, f"test job for {name}", _MISSING,
                             f"no test job builds {name}: add the {' or '.join(builders)} "
                             "stack (`modelb-axi agents --stacks <csv>`, then "
                             "`modelb-axi release-workflow`)"))
    changelog = root / CHANGELOG_NAME
    if not changelog.is_file():
        items.append(_check_item(_AREA_LOCAL, CHANGELOG_NAME, _MISSING,
                                 "absent; add it with a `## [Unreleased]` section"))
    elif _UNRELEASED.search(changelog.read_bytes().decode("utf-8", errors="replace")):
        items.append(_check_item(_AREA_LOCAL, CHANGELOG_NAME, _READY,
                                 "has an [Unreleased] section"))
    else:
        items.append(_check_item(_AREA_LOCAL, CHANGELOG_NAME, _READY,
                                 "note: no [Unreleased] section to release from"))
    return items


def run_release_check(args: argparse.Namespace, home: Path,
                      project_root: Path | None = None) -> int:
    """Entry for the ``release-check`` subcommand (CR-MDB-071 §S5): report the release readiness
    of the project in the current directory — its local items, its GitHub environments and
    secrets (``gh api --method GET``) and its registry checklist — as one AXI envelope (verb
    ``release-check``) with ``items`` and the counts ``ready``, ``missing`` and ``unknown``.
    For an ``npm`` target, ``npm view <name> version`` gives the npm state its token and
    trusted-publisher items follow (CR-MDB-104 §S4.3). The envelope's ``production_branch`` is
    the recorded ``PRODUCTION_BRANCH``, else the derived one with a warning (CR-MDB-123 §S3.3). Read-only: it writes nothing. Exit 0 when nothing is missing, 1 when anything is, 2 on a
    refusal."""
    print("modelb-axi: release-check — report the project's release readiness",
          file=sys.stderr)
    root = project_root if project_root is not None else Path.cwd()
    try:
        if not (root / ".env").is_file():
            raise ScaffoldError(_no_env_refusal(root, "release-check"))
        stacks, value = _release_registry(
            root, None,
            "record the targets with `modelb-axi release-workflow --release-targets <csv>` "
            "(\"\" for no target)")
        targets = _release_targets(value)
        try:
            # CR-MDB-115 §S2: the recorded visibility, else private; no gh runs for it.
            # CR-MDB-123 §S3.3: the recorded production branch, else the derived one with a
            # warning — a release.yml rendered for another branch is stale.
            branch, branch_warning = _recorded_production_branch(root)
            texts = workflows.render(
                stacks, targets, _workflow_sources(home),
                visibility=_recorded_visibility(root) or _DEFAULT_VISIBILITY,
                production_branch=branch)
        except (OSError, ValueError) as exc:
            raise ScaffoldError(f"the release workflow cannot be rendered: {exc}") from exc
    except ScaffoldError as exc:
        print(f"modelb-axi: error: {exc}", file=sys.stderr)
        print(envelope("release-check", False, warnings=[str(exc)], project=str(root)))
        return 2

    parsed = [workflows.parse_target(target) for target in targets]
    names = [name for name, _directory in parsed]
    # GITHUB_TOKEN is the run's own token, never a repository secret.
    secrets = sorted((set(_SECRET_REF.findall(texts[workflows.RELEASE_YML])) - {"GITHUB_TOKEN"})
                     | {_RELEASE_PAT})
    repository, why = _origin_repository(root)
    # CR-MDB-104 §S4.3: the npm state, read once whatever the origin.
    npm_dir = next((directory for name, directory in parsed if name == "npm"), None)
    npm = _npm_state(root / npm_dir) if npm_dir is not None else None
    items = (_local_check_items(root, stacks, parsed, texts)
             + _repository_url_items(root, parsed, repository, why)
             + _github_check_items(root, names, secrets, repository, why, npm)
             + _registry_check_items(names, repository, npm))
    counts = {state: sum(1 for i in items if i["state"] == state)
              for state in (_READY, _MISSING, _UNKNOWN)}
    for i in items:
        print(f"  {i['state']:<7} {i['area']}: {i['item']} — {i['detail']}", file=sys.stderr)
    print(f"  {counts[_READY]} ready, {counts[_MISSING]} missing, {counts[_UNKNOWN]} unknown",
          file=sys.stderr)
    if branch_warning:
        print(f"modelb-axi: warning: {branch_warning}", file=sys.stderr)
    print(envelope(
        "release-check", True,
        warnings=[branch_warning] if branch_warning else [],
        project=str(root),
        stacks=stacks,
        targets=targets,
        production_branch=branch,
        items=items,
        **counts,
    ))
    return 1 if counts[_MISSING] else 0
