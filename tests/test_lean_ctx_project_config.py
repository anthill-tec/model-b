"""The project's lean-ctx config: ``modelb_axi.lean_ctx_config`` renders ``.lean-ctx.toml``, and
``init`` writes it at the root on every lean-ctx verdict, and ``modelb-axi agents`` re-renders it
(CR-MDB-091 §S1, §S2, §S3; PRD D5, amended 2026-10-29).

Contract: ``docs/changes/CR-MDB-091-init-scaffolds-the-lean-ctx-project-config.md`` §S1, §S2, §S3
and their acceptance criteria.

Class map:

- ``LeanCtxConfigRenderTest`` — §S1: ``render_config()`` is the marker line (``MARKER_PREFIX`` plus
  the sha256 of the body) over exactly the two ruled levers, ``[memory.knowledge] max_facts = 500``
  and ``[autonomy] auto_consolidate = false``; it ends with one newline, takes no argument and does
  not depend on ``HOME`` or ``PATH``; ``ownership_state`` classifies it ``intact``, a changed body
  ``hand_modified`` and a marker-less body ``unmanaged``, through ``agents.first_line_ownership``
  looked up at call time.
- ``PlaceProjectConfigTest`` — §S1: ``place_project_config`` writes the render through
  ``agents.place_owned`` (``classify=ownership_state``) and reports ``written`` / ``unchanged`` /
  ``skipped`` / ``unmanaged`` by the ownership rules.
- ``OverrideHazardsDetectorTest`` — §S1: :func:`override_hazards`, the substring-hazard detector,
  proved both ways on synthetic text; ``OverrideHazardsInTheRenderTest`` runs it on the render.
- ``ProcessImportsDetectorTest`` — §S1: :func:`process_imports`, the ``ast`` walk finding an import
  of ``subprocess``, ``os`` or ``shutil``, proved both ways on synthetic modules;
  ``LeanCtxConfigModuleSourceTest`` runs it on ``modelb_axi/lean_ctx_config.py`` and checks the
  module's docstring citations and that it writes through no ``.write_text(``.
- ``InitWritesTheLeanCtxConfigTest`` — §S2: for every shape, exactly one root ``.lean-ctx.toml``
  equal to the render; ``plan_files``, ``planned`` and ``emitted`` list it once; the scaffold
  commit leaves it out and the scaffolded ``.gitignore`` ignores it (MIGRATED at CR-MDB-094
  §S1.4: it was committed); ``--dry-run`` plans it
  and writes nothing; every lean-ctx verdict writes the same file; an unmarked existing file is
  left byte-identical and reported ``unmanaged`` with ``_ownership_warnings``' wording.
- ``AgentsVerbPlacesTheLeanCtxConfigTest`` — §S3, the wired path: ``python3 -m modelb_axi agents``
  writes a missing config after the permission policy, leaves a current one ``unchanged``,
  rewrites an older intact render, skips a hand-modified one (the agent file's warning) until
  ``--force-managed``, never writes an unmarked one (``unmanaged``, the agent file's warning),
  leaves it alone under ``--stacks``, and writes it whatever the recorded lean-ctx verdict.
- ``AgentsVerbLeanCtxConfigFailurePathsTest`` — §S3, failure paths: a ``.lean-ctx.toml`` that is
  a directory exits 3 (``ok: false``, the error named, the agents and the policy in ``written``); a
  run refused for want of a ``.env`` (exit 2) writes no config.
- ``AgentsVerbNamesTheLeanCtxConfigTest`` — §S3, text: the ``agents`` subparser's help and
  description, and its stderr progress line, name the "lean-ctx project config" and the
  "permission policy"; :func:`missing_verb_phrases`, the checker, is proved both ways.
- ``ProjectConfigNoteDetectorTest`` / ``ProjectConfigNoteTest`` — §S4: the scaffolded
  ``AGENTS.md`` lean-ctx section carries one bullet naming ``.lean-ctx.toml`` and
  ``modelb-axi agents``, saying ``lean-ctx trust`` is not needed for the file, naming Pi's
  ``/trust`` as a different decision, and naming ``--force-managed``
  (:func:`project_config_note_findings`, proved both ways on
  ``tests.test_project_tools_setup.GOOD_POINTER``); the ``## Setup`` section names neither
  ``lean-ctx index build`` nor ``lean-ctx trust``.
- ``ContractProjectConfigDetectorTest`` / ``ContractProjectConfigTest`` — §S5:
  ``contracts/lean-ctx.md`` § "Project-scoped levers" records where the levers are set, the
  substring hazard, the re-render that un-trusts the file and ``autonomy.silent_preload``
  (:func:`contract_config_findings`, one cut per pin).
- ``GuideProjectConfigDetectorTest`` / ``GuideProjectConfigTest`` — §S6: the guide's
  ``project-trust`` region carries the config paragraph (:func:`check_trust_lean_ctx_config`,
  proved both ways on ``conforming_guide()`` (from the deleted ``tests/test_install_guide.py``)).
- ``SdistLeanCtxConfigTest`` — §S7: the sdist does not ship a root ``.lean-ctx.toml``.
  (MIGRATED at CR-MDB-094 (§S6): ``ModelBOwnLeanCtxConfigTest`` is removed with its two tests of
  Model B's own committed config; ``InitWritesTheLeanCtxConfigTest`` and the ``agents`` verb
  classes cover the render. Its two sdist tests stay, in this class.)

Why lean-ctx reads only these keys this way (lean-ctx 3.11.4): five keys are merged when the raw
project text merely contains their name, so a comment naming one resets that setting for the
project — :func:`override_hazards` pins that the render names none of them, its marker included.

Isolation (NON-NEGOTIABLE): every ``init`` runs in process in the sandbox of
``tests.test_init_tool_verdicts`` (through ``tests._helpers.InitProjectCase``) — a
hand-written ``install.toml`` under a per-test temp ``MODELB_HOME``, ``HOME`` and
``PI_CODING_AGENT_DIR`` pinned to per-test temp dirs. Every ``agents`` run drives
``python3 -m modelb_axi agents`` in the seeded sandbox of
``tests._helpers.AgentsVerbPolicyCase`` (``HOME``, ``MODELB_HOME``,
``XDG_DATA_HOME`` and ``PI_CODING_AGENT_DIR`` under a per-test temp dir). No test reads the real
``~/.config/lean-ctx``, ``~/.pi`` or ``~/.crucible``, and none runs ``lean-ctx``.

Stdlib only.
"""

import argparse
import ast
import importlib
import inspect
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from functools import lru_cache
from pathlib import Path
from unittest import mock

from modelb_axi import agents, scaffold
from tests import test_agents_verb_permission_policy as _policy
from tests import test_init_tool_verdicts as _verdicts
from tests import test_project_setup_section as _setup
from tests import test_project_tools_setup as _tools
from tests._helpers import (
    _FENCE_RE,
    CONTRACT_LEVERS,
    CONTRACT_LEVERS_ROOT,
    CONTRACT_NOT_STOPPED,
    CONTRACT_REL,
    GOOD_CONTRACT,
    NO_BASH_EXTENSION_REL,
    POLICY_REL,
    SCOPE_PROBING_SKILL_REL,
    VERDICT_ABSENT,
    AgentsVerbPolicyCase,
    InitProjectCase,
    _fence_mask,
    agents_verb_parser,
    complete_verdicts,
    decode_axi,
    missing_report,
    norm_units,
    normalise,
    rule_units,
    satisfying_units,
    section_starting,
    without_project_bundles,
    write_interpreter_fixture,
)
from tests._helpers import requirements_rows as _requirements

REPO_ROOT = Path(__file__).resolve().parent.parent


# ---- the install guide's helpers this module reads (from test_install_guide, deleted 2026-12-19) ----

GUIDE = REPO_ROOT / "docs" / "install-guide.md"


CLI_SOURCE = REPO_ROOT / "modelb_axi" / "cli.py"


# (A) — one exact heading per install topic, in guide order.
PREREQUISITES = "Prerequisites"


STACKS = "Choosing stacks"


PREFLIGHT = "Reading the pre-flight"


WARNINGS = "Warnings: what stops working"


OFFERS = "Install offers"


MISSING = "Missing capabilities"


OUTCOMES = "Install outcomes"


REAL_HOME = "Installing into your home directory"


WIDENING = "Adding stacks later"


TRUST = "Project trust"


MARKED = "Marked regions"


INSTALL_TOPICS = (
    PREREQUISITES, STACKS, PREFLIGHT, WARNINGS, OFFERS, MISSING, OUTCOMES,
    REAL_HOME, WIDENING, TRUST,
)


# (G) — where the installer comes from (VERIFY cycle 100 findings 2/6), and
# the source-copy note that stays true after publishing (CR-MDB-038 \u00a7S4).
# MIGRATED at CR-MDB-063 C3 RED (§S7): each install and update command names `--python 3.14`
# (was: `uv tool install modelb-axi`, `uv tool install .`); the two update commands join them.
INSTALLER_INSTALL = "uv tool install --python 3.14 modelb-axi"


INSTALLER_UPGRADE = "uv tool upgrade --python 3.14 modelb-axi"


SOURCE_COPY_INSTALL = "uv tool install --python 3.14 ."


SOURCE_COPY_UPDATE = "uv tool install --reinstall --python 3.14 ."


_INLINE_CODE_RE = re.compile(r"(`+)(.+?)\1")


def code_texts(text: str) -> list[str]:
    """Every inline code span (outside fences) and every fenced-block line."""
    lines = text.splitlines()
    out = []
    for line, fenced in zip(lines, _fence_mask(lines), strict=True):
        if fenced:
            if not _FENCE_RE.match(line):
                out.append(line)
            continue
        out.extend(m.group(2).strip() for m in _INLINE_CODE_RE.finditer(line))
    return out


def _token_re(term: str) -> re.Pattern:
    return re.compile(r"(?<![\w-])" + re.escape(term) + r"(?![\w-])")


def has_code_token(text: str, term: str) -> bool:
    """``term`` appears as a whole token inside a code span or fenced block."""
    pattern = _token_re(term)
    return any(pattern.search(code) for code in code_texts(text))


def sections(text: str, level: str = "## ") -> dict[str, str]:
    """Heading text -> section text (heading line through the line before
    the next heading of the same level). Headings inside fences ignored."""
    lines = text.splitlines()
    mask = _fence_mask(lines)
    starts = [i for i, (ln, f) in enumerate(zip(lines, mask, strict=True))
              if not f and ln.startswith(level) and not ln.startswith(level.strip() + "#")]
    out: dict[str, str] = {}
    for n, start in enumerate(starts):
        end = starts[n + 1] if n + 1 < len(starts) else len(lines)
        out.setdefault(lines[start][len(level):].strip(), "\n".join(lines[start:end]))
    return out


def install_outcomes() -> list[str]:
    """Every outcome literal ``cli.py`` passes to ``_emit_install_envelope``."""
    tree = ast.parse(CLI_SOURCE.read_text(encoding="utf-8"))
    found = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "_emit_install_envelope" and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
                and node.args[0].value not in found):
            found.append(node.args[0].value)
    return found


def known_stacks() -> list[str]:
    from modelb_axi.scaffold import KNOWN_STACKS
    return list(KNOWN_STACKS)


def verdicts() -> list[str]:
    from modelb_axi.capabilities import ABSENT, DETECTED, UNKNOWN
    from modelb_axi.toolchains import INSTALLED
    return [DETECTED, ABSENT, UNKNOWN, INSTALLED]


def toolchain_installer_terms() -> list[str]:
    """Probe names and installer commands of every toolchain probe that has
    an installer the pre-flight can offer."""
    from modelb_axi.requirements import STACK_TOOLCHAINS, install_display
    terms = []
    for probes in STACK_TOOLCHAINS.values():
        for probe in probes:
            if probe.get("install"):
                for term in (probe["name"], install_display(probe["install"])):
                    if term not in terms:
                        terms.append(term)
    return terms


def policy_dir_name() -> str:
    from modelb_axi.permission_policy import POLICY_RELPATH
    return POLICY_RELPATH.parts[1]


_GROUP_LINE_RE = re.compile(r"^([a-z][a-z0-9-]*(?: [a-z0-9-]+)?): (?:\S+=\S+\s*)+$")


@lru_cache(maxsize=1)
def preflight_prefixes() -> tuple[str, ...]:
    """The pre-flight's group-line prefixes, read from a REAL installer run
    in a sandbox (fake ``uv``/``sandesh``, sandboxed HOME and Pi agent dir,
    ``--stacks python``, no ``--target-root`` so nothing deploys). A stack
    line is normalised to ``stack <name>``."""
    root = Path(tempfile.mkdtemp(prefix="modelb-install-guide-"))
    try:
        bin_dir, home, agent = root / "bin", root / "home", root / "agent"
        for d in (bin_dir, home, agent):
            d.mkdir()
        # MIGRATED at CR-MDB-047 C1 RED (§S1 version floor): a current sandesh.
        # MIGRATED at CR-MDB-064 C2 RED (§S7): `python3` and `uv` are the shared installer
        # fixture's — an interpreter at the 3.14 floor, which the pre-flight requires
        # (CR-MDB-064 §S2), and a `uv` answering `uv python find --system '>=3.14'`.
        write_interpreter_fixture(bin_dir, uv_body="#!/bin/sh\nexit 0\n")
        exe = bin_dir / "sandesh"
        exe.write_text("#!/bin/sh\necho 'sandesh 0.4.0'\nexit 0\n", encoding="utf-8")
        exe.chmod(0o755)
        env = dict(os.environ)
        env["PYTHONPATH"] = str(REPO_ROOT) + (
            os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
        env.update(PATH=str(bin_dir), HOME=str(home), PI_CODING_AGENT_DIR=str(agent))
        env.pop("MODELB_TARGET_ROOT", None)
        result = subprocess.run(
            [sys.executable, "-m", "modelb_axi", "--yes", "--harnesses", "pi",
             "--modelb-home", str(root / "modelb-home"), "--stacks", "python",
             "--allow-missing-capabilities"],
            capture_output=True, text=True, timeout=60,
            stdin=subprocess.DEVNULL, env=env,
        )
    finally:
        shutil.rmtree(root, ignore_errors=True)
    stacks = set(known_stacks())
    prefixes: list[str] = []
    for line in result.stderr.splitlines():
        match = _GROUP_LINE_RE.match(line)
        if not match:
            continue
        prefix = match.group(1)
        if prefix.startswith("stack ") and prefix[len("stack "):] in stacks:
            prefix = "stack <name>"
        if prefix not in prefixes:
            prefixes.append(prefix)
    if not prefixes:
        raise AssertionError(
            "no pre-flight group line could be derived from a sandboxed "
            f"installer run; exit={result.returncode} stderr={result.stderr!r}"
        )
    return tuple(prefixes)


def _section(text: str, heading: str) -> str:
    return sections(text).get(heading, "")


def subcommand_flag(command: str, flag: str) -> str:
    """``flag`` if the installer's ``command`` subcommand declares it, else AssertionError — the
    gate follows the code (CR-MDB-068 §S8)."""
    from modelb_axi.cli import _build_parser
    sub = next(a for a in _build_parser()._actions  # stdlib argparse: the declared actions
               if isinstance(a, argparse._SubParsersAction))
    if command not in sub.choices:
        raise AssertionError(f"the installer parser no longer declares the {command!r} "
                             f"subcommand (declared: {sorted(sub.choices)})")
    flags = {o for action in sub.choices[command]._actions for o in action.option_strings}
    if flag not in flags:
        raise AssertionError(f"`modelb-axi {command}` no longer declares {flag} "
                             f"(declared: {sorted(flags)})")
    return flag


#: The PyPI project page shows the whole guide as the package readme
#: (orchestrator ruling R3, 2026-09-24, cycle 106: prose, not a table).
PYPI_PAGE = "PyPI project page"


def _prose_blocks(section: str) -> list[str]:
    """Paragraphs and list items of ``section`` (fenced code excluded)."""
    lines = section.splitlines()
    mask = _fence_mask(lines)
    text = "\n".join("" if fenced else ln for ln, fenced in zip(lines, mask, strict=True))
    return [b for b in re.split(r"\n\s*\n|\n(?=\s*[-*] )", text) if b.strip()]


#: The verb that re-renders an existing project's policy.
AGENTS_COMMAND = "modelb-axi agents"


def check_trust_policy_rerender(text: str) -> list[str]:
    """CR-MDB-077 §S4: a paragraph (or list item) of ``Project trust`` names
    ``modelb-axi agents`` in code, with ``re-render``, ``policy`` and ``--force-managed`` (the
    verb's own flag) in the same paragraph."""
    flag = subcommand_flag("agents", "--force-managed")
    naming = [b for b in _prose_blocks(_section(text, TRUST)) if has_code_token(b, AGENTS_COMMAND)]
    if not naming:
        return [f"{TRUST}: no paragraph names `{AGENTS_COMMAND}` in code"]
    if any(re.search(r"\bre-render\w*", normalise(b)) and re.search(r"\bpolicy\b", normalise(b))
           and _token_re(flag).search(b) for b in naming):
        return []
    return [f"{TRUST}: the `{AGENTS_COMMAND}` paragraph does not say it re-renders the policy, "
            f"left alone unless `{flag}`"]


#: The conforming guide's installer step (PyPI + the always-true source-copy
#: note, CR-MDB-038 \u00a7S4).
#: MIGRATED at CR-MDB-063 C3 RED (§S7): each form names its update command too.
_CONFORMING_INSTALLER_LINE = (
    f"- The installer, from PyPI: `{INSTALLER_INSTALL}`, updated with `{INSTALLER_UPGRADE}`; "
    f"or, from a source copy: `{SOURCE_COPY_INSTALL}`, updated with `{SOURCE_COPY_UPDATE}`"
)


#: The conforming guide's statement of where workflow permissions come from
#: (CR-MDB-038 \u00a7S3).
_CONFORMING_PERMISSION_SOURCE = (
    "Workflow permissions come from each project's policy, loaded once you run "
    "`/trust` in the project."
)


#: CR-MDB-077 §S4 — the conforming guide's policy list item and its re-render paragraph.
#: MIGRATED at CR-MDB-089 (§S4): the item also allows the process tool and the web tools, named
#: in prose (was: anything not listed asks; the Sandesh tools allowed, except archiving and
#: unarchiving a project).
CONFORMING_POLICY_ITEM = (
    "- its permission policy, `.pi/extensions/pi-permission-system/config.json`: anything not "
    "listed asks; the process tool and the web tools are also allowed; the Sandesh extension's "
    "tools are allowed, except archiving and unarchiving a project, which ask.")


CONFORMING_POLICY_RERENDER = (
    "Run `modelb-axi agents` from an existing project's root to re-render its policy, for "
    "example after upgrading. A policy you have edited is left alone unless `--force-managed`.")


#: CR-MDB-091 §S6 — the conforming guide's lean-ctx project-config paragraph, after the policy
#: re-render paragraph: ``init`` also writes ``.lean-ctx.toml`` (the fact cap, automatic
#: consolidation off); it needs no ``lean-ctx trust``, lean-ctx's decision and not Pi's ``/trust``;
#: ``modelb-axi agents`` re-renders it, an edited one left alone unless ``--force-managed``. It
#: names no policy, so the policy re-render gate still reads its own paragraph alone.
#: ``tests.test_lean_ctx_project_config`` proves its gate on it.
CONFORMING_LEAN_CTX_CONFIG = (
    "`init` also writes `.lean-ctx.toml`, lean-ctx's project config: the knowledge store's fact "
    "cap and automatic consolidation off. It needs no `lean-ctx trust`, which is lean-ctx's "
    "decision and not Pi's `/trust`. `modelb-axi agents` re-renders it; one you have edited is "
    "left alone unless `--force-managed`.")


#: CR-MDB-058 §S7 — the conforming guide's statement of what the marked regions are for.
CONFORMING_MARKED_REGIONS_USE = (
    "Release notes link to this guide. The regions feed the generated package README.")


def conforming_guide() -> str:
    rows = _requirements()
    uv = next(r for r in rows if r["id"] == "uv")
    tier1 = [r for r in rows if r["tier"] == 1]
    always_rest = [r for r in rows if r["scope"] == "always" and r["tier"] != 1 and r["id"] != "uv"]
    prereq = ["Install Pi first; its packages come next."]
    prereq += [f"- `{r['remediation']}`" for r in tier1]
    prereq += [f"- `{uv['remediation']}`", "- `git`, from your package manager.",
               _CONFORMING_INSTALLER_LINE]
    prereq += [f"- `{r['id']}`: `{r['remediation']}`" for r in always_rest]
    stack_lines = ["Choose with `--stacks " + ",".join(known_stacks()) + "`.",
                   " ".join(f"`{s}`" for s in known_stacks()),
                   "A stack installs the `crucible-report-<stack>` bundle; it does not install a toolchain."]
    preflight = ["```"]
    for p in preflight_prefixes():
        preflight.append(("stack <name>:" if p == "stack <name>" else f"{p}:") + " x=y")
    preflight.append("```")
    preflight.append(" ".join(f"`{v}`" for v in verdicts()))
    warnings = [f"- `{r['id']}`: the {r['asset_families'][0]} will not work" for r in rows]
    offers = ["`pi install` and `" + toolchain_installer_terms()[0] + "` are offered; `--yes` never confirms them."]
    required = [r["id"] for r in tier1 if r["policy"] == "required"]
    missing = ["`--allow-missing-capabilities` continues without " + ", ".join(f"`{i}`" for i in required)]
    outcomes = [f"- `{o}`" for o in install_outcomes()]
    bodies = {
        PREREQUISITES: prereq, STACKS: stack_lines, PREFLIGHT: preflight,
        WARNINGS: warnings, OFFERS: offers, MISSING: missing, OUTCOMES: outcomes,
        REAL_HOME: ["Pass `--target-root ~` explicitly."],
        WIDENING: ["Re-run with `--reinstall --stacks python,rust`."],
        # MIGRATED at CR-MDB-077 (§S4): the policy item allows the Sandesh tools except
        # archiving and unarchiving, and a paragraph names the verb that re-renders the policy
        # (was: the load line and the permission source only).
        # MIGRATED at CR-MDB-091 (§S6): the lean-ctx project-config paragraph follows the policy
        # re-render paragraph (CONFORMING_LEAN_CTX_CONFIG).
        TRUST: [f"`.pi/extensions` and `{policy_dir_name()}` load once you run `/trust`.",
                "", _CONFORMING_PERMISSION_SOURCE, "", CONFORMING_POLICY_ITEM, "",
                CONFORMING_POLICY_RERENDER, "", CONFORMING_LEAN_CTX_CONFIG],
    }
    out = ["# Installing", "", "<!-- install-guide:begin install -->", ""]
    for heading in INSTALL_TOPICS:
        out += [f"## {heading}", "", *bodies[heading], ""]
    out += ["<!-- install-guide:end install -->", "", f"## {MARKED}", "",
            "Regions open with `<!-- install-guide:begin <name> -->` and close with "
            "`<!-- install-guide:end <name> -->`.", "",
            # MIGRATED at CR-MDB-058 C3 RED (§S7): the section says what the regions are for.
            CONFORMING_MARKED_REGIONS_USE, "",
            f"The {PYPI_PAGE} shows the whole guide, as the package readme.", ""]
    return "\n".join(out)

#: The module §S1 adds, and its source.
CONFIG_MODULE = "modelb_axi.lean_ctx_config"
CONFIG_SOURCE = REPO_ROOT / "modelb_axi" / "lean_ctx_config.py"

#: §S1's file, marker and body, exactly as the spec writes them.
CONFIG_RELPATH = ".lean-ctx.toml"
MARKER_PREFIX = "# generated by modelb-axi (Model B lean-ctx project config); sha256 "
BODY = "[memory.knowledge]\nmax_facts = 500\n\n[autonomy]\nauto_consolidate = false\n"
LEVERS = {"memory": {"knowledge": {"max_facts": 500}}, "autonomy": {"auto_consolidate": False}}

#: The five keys lean-ctx merges when the raw project text merely contains their name
#: (``override_if_key_present!``), in the order the spec lists them.
OVERRIDE_HAZARD_NAMES = (
    "response_shaping", "compression_level", "compression_aggressiveness", "terse_agent",
    "behavior_nudges",
)

#: The process-running modules §S1's module must not import.
PROCESS_MODULES = ("subprocess", "os", "shutil")


def config_module():
    """``modelb_axi.lean_ctx_config``, imported now. Its absence fails the calling test on an
    assertion naming §S1, never on an import error; any other import failure propagates."""
    try:
        return importlib.import_module(CONFIG_MODULE)
    except ModuleNotFoundError as exc:
        if exc.name != CONFIG_MODULE:
            raise
        raise AssertionError(f"§S1: {CONFIG_MODULE} does not exist "
                             f"({CONFIG_SOURCE.relative_to(REPO_ROOT)})") from exc


def override_hazards(text: str) -> list[str]:
    """The names among :data:`OVERRIDE_HAZARD_NAMES` that ``text`` contains anywhere, in the
    order listed. Case-sensitive, as lean-ctx's ``local_toml.contains`` is."""
    return [name for name in OVERRIDE_HAZARD_NAMES if name in text]


def process_imports(source: str) -> list[str]:
    """The modules among :data:`PROCESS_MODULES` that ``source`` imports anywhere (``import x``,
    ``import x.y``, ``from x import y``; nested scopes included), each once, in the order found."""
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module]
        else:
            continue
        for name in names:
            top = name.split(".")[0]
            if top in PROCESS_MODULES and top not in found:
                found.append(top)
    return found


def _bound_arguments(function, call) -> dict:
    """``call``'s arguments bound to ``function``'s parameter names, whichever way they were
    passed (positionally or by keyword)."""
    return inspect.signature(function).bind(*call.args, **call.kwargs).arguments


# ------------------------------------------------------------------ §S1 the render ----


class LeanCtxConfigRenderTest(unittest.TestCase):
    """§S1 AC — the render: the two levers, the marker over the body, one trailing newline, the
    ownership states, and a render that depends on nothing."""

    def test_the_module_names_the_file_and_the_marker_prefix(self):
        module = config_module()
        self.assertEqual(module.CONFIG_RELPATH, CONFIG_RELPATH)
        self.assertEqual(module.MARKER_PREFIX, MARKER_PREFIX)

    def test_the_render_parses_to_exactly_the_two_levers(self):
        text = config_module().render_config()
        self.assertEqual(tomllib.loads(text), LEVERS,
                         f"§S1: the two ruled levers and no other key; text={text!r}")

    def test_the_first_line_is_the_marker_over_exactly_the_body(self):
        text = config_module().render_config()
        first, newline, rest = text.partition("\n")
        self.assertEqual(newline, "\n", f"§S1: a marker line, then the body; text={text!r}")
        self.assertEqual(first, MARKER_PREFIX + agents.sha256_text(rest),
                         "§S1: the marker is MARKER_PREFIX plus the sha256 of everything after the "
                         "first newline")
        self.assertEqual(rest, BODY, "§S1: exactly the spec's body")
        self.assertEqual([line for line in rest.splitlines() if line.startswith("#")], [],
                         "§S1: no comment but the marker line")

    def test_the_render_ends_with_exactly_one_newline(self):
        text = config_module().render_config()
        self.assertTrue(text.endswith("= false\n"), f"§S1: it ends `= false\\n`; text={text!r}")
        self.assertFalse(text.endswith("\n\n"), f"§S1: one newline, not two; text={text!r}")

    def test_ownership_state_is_intact_then_hand_modified_then_unmanaged(self):
        module = config_module()
        text = module.render_config()
        self.assertEqual(module.ownership_state(text), agents.OWNED_INTACT)
        changed = text.replace("max_facts = 500", "max_facts = 501")
        self.assertNotEqual(changed, text, "precondition: one body character changed")
        self.assertEqual(module.ownership_state(changed), agents.OWNED_HAND_MODIFIED)
        self.assertEqual(module.ownership_state(text.partition("\n")[2]), agents.NOT_OWNED,
                         "§S1: with the marker line removed it is unmanaged")

    def test_ownership_state_delegates_to_first_line_ownership_looked_up_at_call_time(self):
        module = config_module()
        real = agents.first_line_ownership
        with mock.patch.object(agents, "first_line_ownership",
                               return_value="sentinel-state") as classify:
            state = module.ownership_state("some text\n")
        self.assertEqual(state, "sentinel-state",
                         "§S1: the classification is agents.first_line_ownership's, looked up on "
                         "agents at call time")
        classify.assert_called_once()
        arguments = _bound_arguments(real, classify.call_args)
        self.assertEqual((arguments.get("text"), arguments.get("prefix")),
                         ("some text\n", MARKER_PREFIX))
        self.assertEqual(arguments.get("suffix", ""), "", "no suffix: the marker ends at the hash")

    def test_the_render_takes_no_argument_and_returns_the_same_text_every_time(self):
        render = config_module().render_config
        self.assertEqual(list(inspect.signature(render).parameters), [],
                         "§S1: the render takes no argument")
        first = render()
        self.assertEqual(render(), first, "§S1: two calls return the same text")
        sandbox = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with mock.patch.dict(os.environ, {"HOME": str(sandbox / "home"),
                                          "PATH": str(sandbox / "bin")}):
            moved = render()
        self.assertEqual(moved, first, "§S1: the render does not depend on HOME or PATH")


# ------------------------------------------------------------------ §S1 the placement ----


class PlaceProjectConfigTest(unittest.TestCase):
    """§S1 — ``place_project_config`` writes the render at the root under the ownership rules
    and reports each outcome."""

    def setUp(self):
        self.module = config_module()
        self.project = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.path = self.project / CONFIG_RELPATH

    def assert_report(self, report: dict, bucket: str) -> None:
        expected = {key: [] for key in ("written", "unchanged", "skipped", "unmanaged")}
        expected[bucket] = [CONFIG_RELPATH]
        self.assertEqual({key: report.get(key) for key in expected}, expected, report)

    def test_no_config_yet_is_written_and_the_given_report_is_filled_and_returned(self):
        report: dict = {}
        returned = self.module.place_project_config(self.project, report=report)
        self.assertIs(returned, report, "§S1: returns (and fills, when given) report")
        self.assert_report(report, "written")
        self.assertEqual(self.path.read_text(encoding="utf-8"), self.module.render_config())

    def test_a_current_config_is_unchanged_and_without_a_report_one_is_returned(self):
        self.module.place_project_config(self.project)
        before = self.path.read_bytes()
        report = self.module.place_project_config(self.project)
        self.assert_report(report, "unchanged")
        self.assertEqual(self.path.read_bytes(), before)

    def test_a_hand_modified_config_is_skipped_unless_force_managed(self):
        hand = self.module.render_config().replace("max_facts = 500", "max_facts = 900")
        self.path.write_text(hand, encoding="utf-8")
        self.assert_report(self.module.place_project_config(self.project), "skipped")
        self.assertEqual(self.path.read_text(encoding="utf-8"), hand, "left untouched")
        forced = self.module.place_project_config(self.project, force_managed=True)
        self.assert_report(forced, "written")
        self.assertEqual(self.path.read_text(encoding="utf-8"), self.module.render_config())

    def test_an_unmarked_config_is_unmanaged_even_with_force_managed(self):
        unmarked = b"[memory.knowledge]\nmax_facts = 300\n"
        self.path.write_bytes(unmarked)
        for force in (False, True):
            with self.subTest(force_managed=force):
                report = self.module.place_project_config(self.project, force_managed=force)
                self.assert_report(report, "unmanaged")
                self.assertEqual(self.path.read_bytes(), unmarked)

    def test_it_writes_through_place_owned_classifying_with_ownership_state(self):
        real = agents.place_owned
        with mock.patch.object(agents, "place_owned", wraps=real) as place:
            self.module.place_project_config(self.project)
        place.assert_called_once()
        arguments = _bound_arguments(real, place.call_args)
        self.assertEqual(
            (arguments.get("path"), arguments.get("rel"), arguments.get("content"),
             arguments.get("force_managed")),
            (self.path, CONFIG_RELPATH, self.module.render_config(), False))
        self.assertIs(arguments.get("classify"), self.module.ownership_state,
                      "§S1: classify=ownership_state")


# ------------------------------------------------------------------ §S1 the substring hazard ----


class OverrideHazardsDetectorTest(unittest.TestCase):
    """§S1 AC — :func:`override_hazards`, proved both ways on synthetic text."""

    def test_each_name_in_a_comment_line_bites(self):
        for name in OVERRIDE_HAZARD_NAMES:
            with self.subTest(name=name):
                self.assertEqual(override_hazards(f"# {name} stays global\n"), [name])

    def test_each_name_as_a_table_header_bites(self):
        for name in OVERRIDE_HAZARD_NAMES:
            with self.subTest(name=name):
                self.assertEqual(override_hazards(f"[{name}]\nkey = 1\n"), [name])

    def test_near_misses_and_a_differently_cased_name_are_spared(self):
        for text in ("compression_enabled = true\n", "[conversation]\n", "compression\n",
                     "# lean-ctx project config\n", "# Compression_Level\n"):
            with self.subTest(text=text):
                self.assertEqual(override_hazards(text), [])

    def test_the_names_come_back_in_the_listed_order_each_once(self):
        text = "\n".join(f"# {name} {name}" for name in reversed(OVERRIDE_HAZARD_NAMES))
        self.assertEqual(override_hazards(text), list(OVERRIDE_HAZARD_NAMES))


class OverrideHazardsInTheRenderTest(unittest.TestCase):
    """§S1 AC — the render, its marker line included, names none of the five keys."""

    def test_the_render_names_no_substring_merged_key(self):
        self.assertEqual(override_hazards(config_module().render_config()), [])


# ------------------------------------------------------------------ §S1 no lean-ctx command ----


class ProcessImportsDetectorTest(unittest.TestCase):
    """§S1 AC — :func:`process_imports`, proved both ways on synthetic modules."""

    def test_an_import_of_subprocess_bites(self):
        self.assertEqual(process_imports('"""Doc."""\n\nimport subprocess\n'), ["subprocess"])

    def test_a_from_os_import_system_bites(self):
        self.assertEqual(process_imports("from os import system\n"), ["os"])

    def test_shutil_a_dotted_os_import_and_a_nested_import_bite(self):
        source = "import shutil\n\ndef f():\n    import os.path\n    return os.path\n"
        self.assertEqual(process_imports(source), ["shutil", "os"])

    def test_pathlib_and_the_agents_module_are_spared(self):
        source = "from pathlib import Path\n\nfrom modelb_axi import agents\n"
        self.assertEqual(process_imports(source), [])

    def test_a_module_whose_name_only_starts_like_one_is_spared(self):
        self.assertEqual(process_imports("import ostree\nfrom shutilx import y\n"), [])


class LeanCtxConfigModuleSourceTest(unittest.TestCase):
    """§S1 — ``modelb_axi/lean_ctx_config.py`` imports no process-running module, writes through
    no ``.write_text(``, and its docstring cites PRD D5, this section and the DN by its file."""

    def source(self) -> str:
        self.assertTrue(CONFIG_SOURCE.is_file(), f"§S1: {CONFIG_SOURCE.relative_to(REPO_ROOT)} "
                                                 "does not exist")
        return CONFIG_SOURCE.read_text(encoding="utf-8")

    def test_the_module_imports_no_process_running_module(self):
        self.assertEqual(process_imports(self.source()), [],
                         "§S1: Model B never runs lean-ctx (research note §S5.3)")

    def test_the_module_writes_through_no_write_text(self):
        self.assertNotIn(".write_text(", self.source(),
                         "§S1: the module writes only through agents.place_owned")

    def test_the_module_docstring_cites_prd_d5_this_section_and_the_dn_by_its_file(self):
        docstring = ast.get_docstring(ast.parse(self.source())) or ""
        missing = [needle for needle in ("PRD D5", "CR-MDB-091", "§S1",
                                         "DN-multi-harness-deploy-model §D17")
                   if needle not in docstring]
        self.assertEqual(missing, [], f"§S1: the module docstring; got {docstring!r}")


# ------------------------------------------------------------------ §S2 init writes it ----


class InitWritesTheLeanCtxConfigTest(InitProjectCase):
    """§S2 AC — ``init`` writes one ``.lean-ctx.toml`` at the root, whatever the shape and the
    recorded lean-ctx verdict, and leaves an existing unmarked one alone."""

    def configs_under_target(self) -> list[str]:
        return sorted(p.relative_to(self.target).as_posix()
                      for p in self.target.rglob(CONFIG_RELPATH)
                      if ".git" not in p.relative_to(self.target).parts)

    def use_target(self, label: str) -> None:
        self.target = self.root / f"proj-{label}"

    def test_plan_files_lists_the_config_once_at_the_root_and_never_under_a_sub_project(self):
        for subs in ([], [str(sub) for sub in _setup.SUBS]):
            with self.subTest(subs=subs):
                plan = scaffold.plan_files(subs)
                self.assertEqual(plan.count(CONFIG_RELPATH), 1, f"§S2: listed once; plan={plan!r}")
                self.assertEqual([p for p in plan if p.endswith("/" + CONFIG_RELPATH)], [],
                                 "§S2: a monorepo sub-project gets none")

    def test_every_shape_writes_one_root_config_equal_to_the_render(self):
        for mode, shape in _setup.SHAPES:
            with self.subTest(mode=mode, shape=shape):
                self.use_target(f"{mode.replace(':', '')}-{shape.split(':')[0]}")
                axi, _err = self.init_ok(mode=mode, repo_shape=shape)
                self.assertEqual(self.configs_under_target(), [CONFIG_RELPATH],
                                 "§S2: exactly one .lean-ctx.toml, at the root")
                self.assertEqual(self.text(CONFIG_RELPATH), config_module().render_config())
                planned, emitted = axi.get("planned", []), axi.get("emitted", [])
                self.assertEqual((planned.count(CONFIG_RELPATH), emitted.count(CONFIG_RELPATH)),
                                 (1, 1), f"planned={planned!r} emitted={emitted!r}")
                self.assertEqual(len(emitted), len(set(emitted)), "each file emitted once")
                self.assertEqual(set(emitted), self.on_disk(), "emitted equals the files on disk")

    # MIGRATED at CR-MDB-094 (§S1.1, §S1.4): was
    # test_every_shape_commits_the_config_and_the_gitignore_does_not_ignore_it; the block
    # ignores `/.lean-ctx.toml`, so the scaffold commit no longer carries it.
    def test_every_shape_ignores_the_config_and_leaves_it_out_of_the_commit(self):
        for mode, shape in _setup.SHAPES:
            with self.subTest(mode=mode, shape=shape):
                self.use_target(f"git-{mode.replace(':', '')}-{shape.split(':')[0]}")
                self.init_ok(mode=mode, repo_shape=shape, no_commit=False)
                self.assertTrue((self.target / CONFIG_RELPATH).is_file(), "§S2: init writes it")
                tracked = subprocess.run(
                    ["git", "-C", str(self.target), "ls-files"], capture_output=True, text=True,
                    timeout=30, check=True).stdout.splitlines()
                self.assertNotIn(CONFIG_RELPATH, tracked,
                                 "CR-MDB-094 §S1.4: the scaffold commit does not carry it")
                ignored = subprocess.run(
                    ["git", "-C", str(self.target), "check-ignore", "-q", CONFIG_RELPATH],
                    capture_output=True, text=True, timeout=30)
                self.assertEqual(ignored.returncode, 0,
                                 "CR-MDB-094 §S1.1: the scaffolded .gitignore ignores it")

    def test_dry_run_plans_the_config_once_at_the_root_and_writes_nothing(self):
        axi, _err = self.init_ok(mode=_setup.MULTI, repo_shape=_setup.MONOREPO, dry_run=True)
        planned = axi.get("planned", [])
        self.assertEqual(planned.count(CONFIG_RELPATH), 1, f"§S2: planned once; {planned!r}")
        self.assertEqual([p for p in planned if p.endswith("/" + CONFIG_RELPATH)], [],
                         "§S2: at the root only")
        self.assertEqual(axi.get("emitted"), [], "a dry run emits nothing")
        self.assertFalse(self.target.exists(), "--dry-run writes nothing")

    def test_every_lean_ctx_verdict_writes_the_same_config(self):
        """PRD D5, ruled 2026-10-29: present, absent, unknown or unrecorded, the same file."""
        for verdict, reported in (("detected", _verdicts.PRESENT), ("absent", _verdicts.ABSENT),
                                  ("unknown", _verdicts.UNKNOWN), (None, _verdicts.UNKNOWN)):
            with self.subTest(verdict=verdict):
                verdicts = complete_verdicts("detected")
                if verdict is None:
                    del verdicts["lean-ctx"]
                else:
                    verdicts["lean-ctx"] = verdict
                self.write_install(verdicts)
                self.use_target(f"verdict-{verdict}")
                axi, _err = self.init_ok()
                self.assertEqual((axi.get("tools") or {}).get("lean-ctx"), reported,
                                 "precondition: the run read the recorded verdict")
                self.assertEqual(self.text(CONFIG_RELPATH), config_module().render_config(),
                                 f"§S2: lean-ctx {verdict or 'unrecorded'} writes the same file")

    def test_an_unmarked_existing_config_is_left_alone_and_reported_unmanaged(self):
        unmarked = b"# my own lean-ctx settings\n[memory.knowledge]\nmax_facts = 300\n"
        self.target.mkdir()
        (self.target / CONFIG_RELPATH).write_bytes(unmarked)
        axi, _err = self.init_ok()
        self.assertEqual((self.target / CONFIG_RELPATH).read_bytes(), unmarked,
                         "§S2: an unmarked .lean-ctx.toml stays byte-identical")
        self.assertIn(CONFIG_RELPATH, axi.get("unmanaged") or [], f"§S2: unmanaged; axi={axi!r}")
        self.assertNotIn(CONFIG_RELPATH, axi.get("emitted") or [])
        expected = scaffold._ownership_warnings([], [CONFIG_RELPATH])
        self.assertEqual(len(expected), 1, "precondition: one unmanaged warning")
        warnings = axi.get("warnings") or []
        self.assertEqual(warnings.count(expected[0]), 1,
                         f"§S2: one warning in _ownership_warnings' unmanaged wording; "
                         f"warnings={warnings!r}")


# ------------------------------------------------------------------ §S3 agents re-renders it ----

#: §S3 AC, text: the two phrases the ``agents`` verb's help, description and progress line name.
VERB_PHRASES = ("lean-ctx project config", "permission policy")


def missing_verb_phrases(text: str | None) -> list[str]:
    """The phrases among :data:`VERB_PHRASES` that ``text`` does not contain, in the order listed;
    whitespace-normalised and case-insensitive."""
    normalised = " ".join((text or "").split()).lower()
    return [phrase for phrase in VERB_PHRASES if phrase not in normalised]


class _AgentsVerbConfigCase(AgentsVerbPolicyCase):
    """The seeded sandbox of ``tests.test_agents_verb_permission_policy``, and the config in it."""

    def setUp(self):
        super().setUp()
        self.config = self.project / CONFIG_RELPATH

    def hand_modified_config(self) -> str:
        """Today's marker line over a hand-edited body."""
        edited = config_module().render_config().replace("max_facts = 500", "max_facts = 900")
        self.assertEqual(config_module().ownership_state(edited), agents.OWNED_HAND_MODIFIED,
                         "fixture precondition: a hand-modified config")
        return edited

    def older_intact_config(self) -> str:
        """An older render: a body with ``max_facts = 200``, its marker recomputed with
        ``agents.sha256_text`` so it is intact."""
        body = BODY.replace("max_facts = 500", "max_facts = 200")
        older = f"{MARKER_PREFIX}{agents.sha256_text(body)}\n{body}"
        self.assertEqual(config_module().ownership_state(older), agents.OWNED_INTACT,
                         "fixture precondition: an intact marker")
        self.assertNotEqual(older, config_module().render_config(),
                            "fixture precondition: an older render, not today's")
        return older

    def assert_config_gets_the_agents_warning(self, axi: dict, agent_rel: str) -> None:
        """The config's warning is the one ``agent_rel`` gets, with the config's path."""
        warnings = axi.get("warnings") or []
        agent_hits = [w for w in warnings if agent_rel in w]
        self.assertEqual(len(agent_hits), 1,
                         f"fixture precondition: one warning for {agent_rel}; {warnings!r}")
        expected = agent_hits[0].replace(agent_rel, CONFIG_RELPATH)
        self.assertEqual([w for w in warnings if CONFIG_RELPATH in w], [expected],
                         "§S3: a skipped or unmanaged config gets the warning an agent file gets")


class AgentsVerbPlacesTheLeanCtxConfigTest(_AgentsVerbConfigCase):
    """§S3 AC "the wired path", one test per bullet."""

    def test_no_config_yet_is_written_after_the_policy_and_reported_in_written_only(self):
        self.assertFalse(self.config.exists(), "fixture precondition: no config yet")
        axi, _ = self.agents_ok()
        self.assertTrue(self.config.is_file(), "§S3: the verb writes the missing config")
        self.assertEqual(self.config.read_text(encoding="utf-8"), config_module().render_config(),
                         "§S3: the written config is render_config()")
        self.assert_listed_once(axi, "written", CONFIG_RELPATH)
        written = axi.get("written") or []
        self.assertIn(POLICY_REL, written, "fixture precondition: the policy is written")
        self.assertGreater(written.index(CONFIG_RELPATH), written.index(POLICY_REL),
                           f"§S3: the config is placed after the permission policy; {written!r}")

    def test_an_identical_config_is_reported_unchanged_only_and_left_byte_identical(self):
        current = config_module().render_config()
        self.seed(CONFIG_RELPATH, current)
        axi, _ = self.agents_ok()
        self.assertEqual(self.config.read_bytes(), current.encode("utf-8"))
        self.assert_listed_once(axi, "unchanged", CONFIG_RELPATH)

    def test_an_older_render_under_an_intact_marker_is_rewritten_and_reported_written_only(self):
        self.seed(CONFIG_RELPATH, self.older_intact_config())
        axi, _ = self.agents_ok()
        self.assertEqual(self.config.read_text(encoding="utf-8"), config_module().render_config(),
                         "§S3: an intact older render is rewritten to today's")
        self.assert_listed_once(axi, "written", CONFIG_RELPATH)

    def test_a_hand_modified_config_is_skipped_with_the_agents_warning_then_rewritten_when_forced(
            self):
        edited = self.hand_modified_config()
        self.seed(CONFIG_RELPATH, edited)
        self.seed(_policy.SKIPPED_AGENT_REL,
                  self.rendered_agent(_policy.SKIPPED_AGENT_REL) + "\nhand edit\n")
        axi, result = self.agents_ok()
        self.assertEqual(self.config.read_bytes(), edited.encode("utf-8"),
                         "§S3: a skipped config is byte-identical to its seed")
        self.assert_listed_once(axi, "skipped", CONFIG_RELPATH)
        self.assert_config_gets_the_agents_warning(axi, _policy.SKIPPED_AGENT_REL)
        self.assertIn(CONFIG_RELPATH, result.stderr, "the warning reaches stderr too")

        forced, _ = self.agents_ok("--force-managed")
        self.assertEqual(self.config.read_text(encoding="utf-8"), config_module().render_config(),
                         "§S3: --force-managed rewrites a hand-modified config")
        self.assert_listed_once(forced, "written", CONFIG_RELPATH)

    def test_an_unmarked_config_is_never_written_and_is_reported_unmanaged_with_the_warning(self):
        unmarked = "[memory.knowledge]\nmax_facts = 300\n"
        self.seed(CONFIG_RELPATH, unmarked)
        self.seed(_policy.UNMANAGED_AGENT_REL, _policy.UNMARKED_AGENT)
        for extra in ((), ("--force-managed",)):
            with self.subTest(flags=extra):
                axi, _ = self.agents_ok(*extra)
                self.assertEqual(self.config.read_bytes(), unmarked.encode("utf-8"),
                                 "§S3: an unmarked config is byte-identical to its seed")
                self.assert_listed_once(axi, "unmanaged", CONFIG_RELPATH)
                self.assert_config_gets_the_agents_warning(axi, _policy.UNMANAGED_AGENT_REL)

    def test_the_stacks_flag_leaves_an_intact_current_config_byte_identical_and_unchanged(self):
        current = config_module().render_config()
        self.seed(CONFIG_RELPATH, current)
        axi, _ = self.agents_ok("--stacks", "python,rust")
        self.assertEqual(axi.get("stacks"), ["python", "rust"], "fixture: the new stack set")
        self.assertEqual(self.config.read_bytes(), current.encode("utf-8"),
                         "§S3: --stacks changes nothing in the config (the render takes no stack)")
        self.assert_listed_once(axi, "unchanged", CONFIG_RELPATH)

    def test_lean_ctx_recorded_absent_writes_the_same_config(self):
        self.write_install(VERDICT_ABSENT)
        axi, _ = self.agents_ok()
        self.assertEqual(self.config.read_text(encoding="utf-8") if self.config.is_file() else None,
                         config_module().render_config(),
                         "§S3: lean-ctx recorded absent writes the same render_config()")
        self.assert_listed_once(axi, "written", CONFIG_RELPATH)


class AgentsVerbLeanCtxConfigFailurePathsTest(_AgentsVerbConfigCase):
    """§S3 AC "failure paths"."""

    def test_a_config_path_that_is_a_directory_exits_3_with_ok_false_naming_the_error(self):
        self.config.mkdir()
        result = self.run_agents()
        axi = decode_axi(result.stdout)
        self.assertEqual((result.returncode, axi.get("verb"), axi.get("ok")), (3, "agents", False),
                         f"§S3: an I/O error on the config exits 3 with an ok:false envelope; "
                         f"stdout={result.stdout!r} stderr={result.stderr!r}")
        warnings = axi.get("warnings") or []
        self.assertEqual(len(warnings), 1, f"one warning, the error; {warnings!r}")
        self.assertIn(CONFIG_RELPATH, warnings[0], "§S3: the warning names the error on that path")
        # MIGRATED at CR-MDB-120 (§S2.1): the per-project bundles are written with the agents;
        # filtered out of the pin, the python report bundle checked present.
        self.assertIn(_policy.PYTHON_BUNDLE_REL, axi.get("written") or [],
                      "CR-MDB-120 §S2.1: the python report bundle")
        # MIGRATED at CR-MDB-103 (§S2.2): and the general-purpose definition.
        # MIGRATED at CR-MDB-103 (§S4.3, VERIFY F1; the user's ruling 2026-12-08: the set a verb
        # writes is an output, asserted exactly): the exact written set is restored, with the
        # general-purpose file in it.
        # MIGRATED at CR-MDB-119 (§S2/AC6): and python's `scope-probing` stack skill.
        # MIGRATED at CR-MDB-121 (§S2): and the no-bash extension, placed with the policy (both
        # Pi-only), before the lean-ctx config.
        self.assertEqual(sorted(without_project_bundles(axi.get("written") or [])),
                         sorted((*_policy.AGENT_RELS, _policy.GENERAL_PURPOSE_REL,
                                 SCOPE_PROBING_SKILL_REL, POLICY_REL,
                                 NO_BASH_EXTENSION_REL)),
                         "§S3: written lists the agent files, the stack skill, the policy and "
                         "the no-bash extension")
        self.assertTrue(self.config.is_dir(), "the directory is left as it was")

    def test_a_run_without_a_env_exits_2_and_creates_no_config(self):
        (self.project / ".env").unlink()
        result = self.run_agents()
        axi = decode_axi(result.stdout)
        self.assertEqual((result.returncode, axi.get("ok")), (2, False),
                         f"§S3: a validation refusal exits 2; stderr={result.stderr!r}")
        self.assertFalse(self.config.exists(), "§S3: a refused run writes no config")


class AgentsVerbNamesTheLeanCtxConfigTest(_AgentsVerbConfigCase):
    """§S3 AC "text": the ``agents`` subparser's help and description, and its one stderr progress
    line, name the lean-ctx project config and still name the permission policy."""

    def agents_subcommand(self) -> tuple[argparse.Action, argparse.ArgumentParser]:
        return agents_verb_parser()

    def test_the_help_names_the_lean_ctx_project_config_and_the_permission_policy(self):
        choice, _parser = self.agents_subcommand()
        self.assertEqual(missing_verb_phrases(choice.help), [], f"§S3: the help; {choice.help!r}")

    def test_the_description_names_the_lean_ctx_project_config_and_the_permission_policy(self):
        _choice, parser = self.agents_subcommand()
        self.assertEqual(missing_verb_phrases(parser.description), [],
                         f"§S3: the description; {parser.description!r}")

    def test_the_stderr_progress_line_names_the_lean_ctx_project_config_and_the_policy(self):
        _axi, result = self.agents_ok()
        progress = [ln for ln in result.stderr.splitlines() if ln.startswith("modelb-axi: agents")]
        self.assertEqual(len(progress), 1, f"one progress line; stderr={result.stderr!r}")
        self.assertEqual(missing_verb_phrases(progress[0]), [],
                         f"§S3: the progress line; {progress[0]!r}")


class MissingVerbPhrasesCheckerTest(unittest.TestCase):
    """§S3 AC "text" — :func:`missing_verb_phrases`, proved both ways."""

    def test_text_naming_both_phrases_passes_whitespace_and_case_aside(self):
        self.assertEqual(missing_verb_phrases(
            "re-render the agents, the Lean-Ctx  Project\nConfig and the permission\tPOLICY"), [])

    def test_text_naming_only_the_permission_policy_bites(self):
        self.assertEqual(missing_verb_phrases("re-render the agents and the permission policy"),
                         ["lean-ctx project config"])

    def test_text_naming_only_the_lean_ctx_project_config_bites(self):
        self.assertEqual(missing_verb_phrases("re-render the agents and the lean-ctx project config"),
                         ["permission policy"])

    def test_near_misses_and_none_bite_on_both(self):
        for text in ("the lean-ctx config and the policy", "", None):
            with self.subTest(text=text):
                self.assertEqual(missing_verb_phrases(text), list(VERB_PHRASES))


# ------------------------------------------------------------------ "lean-ctx trust" wording ----
# §S4 and §S6 read the same two things in one unit: a sentence saying ``lean-ctx trust`` is
# not needed for the file, and a separate clause naming Pi's ``/trust`` as a different decision.

#: The literal that names lean-ctx's own trust command, on normalised text.
LEAN_CTX_TRUST = "lean-ctx trust"
#: A negation (§S4/§S6 AC: ``no``, ``not`` or ``never``).
_NEGATION_RE = re.compile(r"\b(?:no|not|never)\b")
#: How far before ``lean-ctx trust`` the negation may start (§S4/§S6 AC: 40 characters).
NEGATION_REACH = 40
#: Sentence ends (``;`` included) and clause breaks, on normalised text.
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.;!?])\s+")
_CLAUSE_SPLIT_RE = re.compile(r"[,;:()—–]")
#: Pi's own trust command, named as Pi's.
_PI_TRUST_RE = re.compile(r"\bpi's /trust(?![\w-])")
#: A word setting Pi's ``/trust`` apart from lean-ctx's.
_CONTRAST_RE = re.compile(r"\b(?:not|never|different|separate|unlike|rather than|instead of)\b")


def says_lean_ctx_trust_not_needed(unit: str) -> bool:
    """A sentence of the normalised ``unit`` puts a negation (``no``, ``not``, ``never``) at most
    :data:`NEGATION_REACH` characters before ``lean-ctx trust``, with no ``/trust`` between them —
    so a negation that belongs to the Pi ``/trust`` clause does not count."""
    for sentence in _SENTENCE_SPLIT_RE.split(unit):
        for trust in re.finditer(re.escape(LEAN_CTX_TRUST), sentence):
            for negation in _NEGATION_RE.finditer(sentence):
                if (negation.end() <= trust.start()
                        and trust.start() - negation.start() <= NEGATION_REACH
                        and "/trust" not in sentence[negation.end():trust.start()]):
                    return True
    return False


def names_pi_trust_as_a_different_decision(unit: str) -> bool:
    """A clause of the normalised ``unit`` names Pi's ``/trust`` with a contrast word (``not``,
    ``different``, ...), the clause does not itself name ``lean-ctx trust``, and its sentence
    names a ``decision``."""
    for sentence in _SENTENCE_SPLIT_RE.split(unit):
        if not re.search(r"\bdecision\b", sentence):
            continue
        for clause in _CLAUSE_SPLIT_RE.split(sentence):
            if (_PI_TRUST_RE.search(clause) and _CONTRAST_RE.search(clause)
                    and LEAN_CTX_TRUST not in clause):
                return True
    return False


# ------------------------------------------------------------------ §S4 the note ----

#: §S4 AC "the note": the findings :func:`project_config_note_findings` names, in order.
NOTE_FILE_AND_VERB = "names .lean-ctx.toml and modelb-axi agents"
NOTE_NO_TRUST_NEEDED = "says lean-ctx trust is not needed for the file"
NOTE_PI_TRUST = "names Pi's /trust as a different decision"
NOTE_FORCE_MANAGED = "names --force-managed"
NOTE_KNOWLEDGE_CLI = "names lean-ctx knowledge"
NOTE_PINS = (NOTE_FILE_AND_VERB, NOTE_NO_TRUST_NEEDED, NOTE_PI_TRUST, NOTE_FORCE_MANAGED)

_CONFIG_FILE_RE = re.compile(r"(?<![\w-])\.lean-ctx\.toml(?![\w-])")
_AGENTS_VERB_RE = re.compile(r"(?<![\w-])modelb-axi agents(?![\w-])")
_FORCE_MANAGED_RE = re.compile(r"(?<![\w-])--force-managed(?![\w-])")


def _note_unit_findings(unit: str) -> list[str]:
    """What the normalised bullet ``unit`` lacks of §S4's note, and ``lean-ctx knowledge`` if it
    names it."""
    out = []
    if not (_CONFIG_FILE_RE.search(unit) and _AGENTS_VERB_RE.search(unit)):
        out.append(NOTE_FILE_AND_VERB)
    if not says_lean_ctx_trust_not_needed(unit):
        out.append(NOTE_NO_TRUST_NEEDED)
    if not names_pi_trust_as_a_different_decision(unit):
        out.append(NOTE_PI_TRUST)
    if not _FORCE_MANAGED_RE.search(unit):
        out.append(NOTE_FORCE_MANAGED)
    if "lean-ctx knowledge" in unit:
        out.append(NOTE_KNOWLEDGE_CLI)
    return out


def project_config_note_findings(section: str) -> list[str]:
    """§S4 AC: what the lean-ctx ``section`` of an ``AGENTS.md`` lacks of the project-config note
    — ONE bullet (``tests.test_project_tools_setup._bullet_units``, normalised) carrying
    :data:`NOTE_PINS` and not naming ``lean-ctx knowledge``. Empty when one bullet carries it all;
    otherwise the findings of the closest bullet, so splitting the note across two bullets bites."""
    units = [normalise(unit) for unit in _tools._bullet_units(section)]
    if not units:
        return list(NOTE_PINS)
    return min((_note_unit_findings(unit) for unit in units), key=len)


def setup_lean_ctx_task_findings(body: str) -> list[str]:
    """§S4 AC: each normalised unit of a ``## Setup`` ``body`` naming ``lean-ctx index build``
    or ``lean-ctx trust`` (no such Setup task)."""
    return [unit for unit in norm_units(body)
            if "lean-ctx index build" in unit or LEAN_CTX_TRUST in unit]


class ProjectConfigNoteDetectorTest(unittest.TestCase):
    """§S4 AC — :func:`project_config_note_findings`, proved both ways on
    ``tests.test_project_tools_setup.GOOD_POINTER`` (whose last bullet is the note): each pin is
    removed alone by one cut."""

    NOTE = _tools.GOOD_PROJECT_CONFIG_NOTE

    def cut(self, old: str, new: str, *, count: int = 1) -> str:
        """``GOOD_POINTER`` with ``old`` replaced by ``new`` inside the note only."""
        self.assertEqual(self.NOTE.count(old), count, f"cut anchor {old!r}")
        self.assertEqual(_tools.GOOD_POINTER.count(self.NOTE), 1, "the note is in GOOD_POINTER")
        return _tools.GOOD_POINTER.replace(self.NOTE, self.NOTE.replace(old, new))

    def test_the_good_section_carrying_the_note_has_no_finding(self):
        self.assertEqual(project_config_note_findings(_tools.GOOD_POINTER), [])

    def test_the_note_alone_has_no_finding_and_the_rest_of_the_section_lacks_it_all(self):
        self.assertEqual(project_config_note_findings("## lean-ctx (x)\n" + self.NOTE), [])
        without = _tools.GOOD_POINTER.replace(self.NOTE, "")
        self.assertEqual(project_config_note_findings(without), list(NOTE_PINS),
                         "today's section (no note) lacks every pin")
        self.assertEqual(project_config_note_findings("## lean-ctx (x)\n"), list(NOTE_PINS))

    def test_the_good_section_still_passes_pointer_findings(self):
        """The note stays clear of CR-MDB-088's checks: no ``lean-ctx knowledge`` unnegated."""
        self.assertEqual(_tools.pointer_findings(_tools.GOOD_POINTER, "kb-cat"), [])

    def test_each_pin_is_lost_by_its_one_cut(self):
        cases = {
            "no .lean-ctx.toml": (
                self.cut("`.lean-ctx.toml` sets", "lean-ctx config sets"), [NOTE_FILE_AND_VERB]),
            "no modelb-axi agents": (
                self.cut("`modelb-axi agents`", "the agents verb", count=2), [NOTE_FILE_AND_VERB]),
            "no negation before lean-ctx trust": (
                self.cut("It needs no `lean-ctx trust`", "It needs `lean-ctx trust`"),
                [NOTE_NO_TRUST_NEEDED]),
            "no Pi /trust clause": (
                self.cut(", which is lean-ctx's own decision and not Pi's `/trust`.", "."),
                [NOTE_PI_TRUST]),
            "Pi /trust with no contrast": (
                self.cut("and not Pi's `/trust`", "like Pi's `/trust`"), [NOTE_PI_TRUST]),
            "Pi /trust with no decision": (
                self.cut("lean-ctx's own decision and not", "lean-ctx's own call and not"),
                [NOTE_PI_TRUST]),
            "no --force-managed": (self.cut("`--force-managed`", "a flag"), [NOTE_FORCE_MANAGED]),
            "names lean-ctx knowledge": (
                self.cut("the knowledge store's fact cap", "the lean-ctx knowledge store's fact cap"),
                [NOTE_KNOWLEDGE_CLI]),
        }
        for label, (text, expected) in cases.items():
            with self.subTest(case=label):
                self.assertNotEqual(text, _tools.GOOD_POINTER, "the cut changes the fixture")
                self.assertEqual(project_config_note_findings(text), expected)

    def test_a_unit_whose_only_negation_sits_in_the_pi_trust_clause_bites(self):
        """§S4 AC: "run `lean-ctx trust`, not Pi's `/trust`" says lean-ctx trust IS needed."""
        after = self.cut("It needs no `lean-ctx trust`, and",
                         "Run `lean-ctx trust`, not Pi's `/trust`, for it, and")
        self.assertEqual(project_config_note_findings(after), [NOTE_NO_TRUST_NEEDED])
        before = self.cut("It needs no `lean-ctx trust`, and",
                          "It needs not Pi's `/trust` but `lean-ctx trust`, and")
        self.assertEqual(project_config_note_findings(before), [NOTE_NO_TRUST_NEEDED],
                         "a negation before Pi's /trust does not reach past it")

    def test_the_negation_reaches_forty_characters_and_no_further(self):
        near = "it needs no " + "x" * 25 + " lean-ctx trust."
        far = "it needs no " + "x" * 40 + " lean-ctx trust."
        self.assertTrue(says_lean_ctx_trust_not_needed(near))
        self.assertFalse(says_lean_ctx_trust_not_needed(far))
        self.assertFalse(says_lean_ctx_trust_not_needed("it needs no key. lean-ctx trust."),
                         "the negation must be in the same sentence")
        self.assertFalse(says_lean_ctx_trust_not_needed("cannot lean-ctx trust."),
                         "not inside a word is not a negation")

    def test_splitting_the_note_across_two_bullets_bites(self):
        split_force = self.cut(". A hand-edited\n  file", ".\n- A hand-edited\n  file")
        self.assertEqual(project_config_note_findings(split_force), [NOTE_FORCE_MANAGED])
        split_trust = self.cut(" A security-sensitive key", "\n- A security-sensitive key")
        self.assertEqual(project_config_note_findings(split_trust),
                         [NOTE_PI_TRUST, NOTE_FORCE_MANAGED])


class SetupLeanCtxTaskDetectorTest(unittest.TestCase):
    """§S4 AC — :func:`setup_lean_ctx_task_findings`, proved both ways."""

    def test_a_setup_task_naming_index_build_or_lean_ctx_trust_bites(self):
        for task in ("- Run `lean-ctx index build` once.", "- Run `lean-ctx trust` in the root."):
            with self.subTest(task=task):
                self.assertEqual(len(setup_lean_ctx_task_findings(f"## Setup\n{task}\n")), 1)

    def test_other_tasks_and_pis_trust_are_spared(self):
        body = ("## Setup\n- Register with Crucible.\n- Run `/trust` in Pi.\n"
                "- Build the lean-ctx index? No: it builds itself.\n")
        self.assertEqual(setup_lean_ctx_task_findings(body), [])


class ProjectConfigNoteTest(InitProjectCase):
    """§S4 AC (PRD D5, ruled 2026-10-29): the render, and the root and ``a/AGENTS.md`` of a
    scaffolded monorepo, each carry the note in their one lean-ctx section, whatever the verdict;
    the ``## Setup`` section names no lean-ctx task."""

    def test_the_renderer_carries_the_note(self):
        section = scaffold._render_lean_ctx_section("kb-render")
        self.assertEqual(len(_tools._lean_ctx_sections(section)), 1, section)
        self.assertEqual(project_config_note_findings(section), [], section)

    def test_the_root_and_sub_project_agents_md_carry_the_note_whatever_the_verdict(self):
        for verdict in ("detected", "absent"):
            with self.subTest(lean_ctx=verdict):
                self.install_with(**{"lean-ctx": verdict})
                self.target = self.root / f"proj-{verdict}"
                self.init_ok(repo_shape="monorepo:a")
                for rel in ("AGENTS.md", "a/AGENTS.md"):
                    found = _tools._lean_ctx_sections(self.text(rel))
                    self.assertEqual(len(found), 1, f"{rel}: one lean-ctx section")
                    self.assertEqual(project_config_note_findings(found[0]), [],
                                     f"§S4: {rel} carries the note; {found[0]!r}")

    def test_the_setup_section_names_no_lean_ctx_task(self):
        self.init_ok()
        body = _setup.setup_body(self.text("AGENTS.md"))
        self.assertTrue(body, "precondition: the root AGENTS.md has a Setup section")
        self.assertEqual(setup_lean_ctx_task_findings(body), [],
                         "§S4: no lean-ctx index build task and no trust task")


# ------------------------------------------------------------------ §S5 the contract ----

#: §S5's section: ``contracts/lean-ctx.md`` § "Project-scoped levers".
LEVERS_HEADING = "Project-scoped levers"
#: §S5 AC: the new pins, one unit each (``tests._helpers.rule_units``:
#: normalised, backticks dropped, lower-cased).
CONTRACT_CONFIG_PINS = {
    "where the levers are set": (
        r"(?<![\w-])\.lean-ctx\.toml(?![\w-])", r"\bmodelb-axi init\b",
        r"(?:^|\s)#\s+(?:[\w-]+\s+){0,2}marker\b", r"\bmodelb-axi agents\b"),
    "the substring hazard": (
        *(rf"\b{name}\b" for name in OVERRIDE_HAZARD_NAMES),
        r"\bconfig::merge_local\b", r"rust/src/core/config/merge\.rs"),
    "a re-render un-trusts the file": (
        r"\bre-render", r"\bcontent hash\b", r"\blean-ctx trust\b"),
    "any project file sets silent_preload": (
        r"\bautonomy\.silent_preload\b", r"\btrue\b", r"\bconfig::merge_local\b"),
}


def contract_config_findings(section: str) -> list[str]:
    """§S5 AC: the name of each :data:`CONTRACT_CONFIG_PINS` entry no single unit of ``section``
    carries whole."""
    units = rule_units(section)
    return [name for name, rule in CONTRACT_CONFIG_PINS.items()
            if not any(all(re.search(p, unit) for p in rule) for unit in units)]


def levers_section(text: str) -> str:
    """The body of § "Project-scoped levers"; an ``AssertionError`` when there is none."""
    body = section_starting(text, LEVERS_HEADING)
    if body is None:
        raise AssertionError(f"no heading starting {LEVERS_HEADING!r}")
    return body


#: §S5 — the new bullets, in the spec's words, after the section's last paragraph.
GOOD_CONTRACT_CONFIG = """\
Where the levers are set, and what the project file does:
- `modelb-axi init` writes the levers to the project root's `.lean-ctx.toml`, under a first-line
  `#` ownership marker, and `modelb-axi agents` re-renders it for an existing project. The file
  raises lean-ctx's default 200-fact cap to 500.
- lean-ctx merges `response_shaping`, `compression_level`, `compression_aggressiveness`,
  `terse_agent` and `behavior_nudges` when the file's text merely contains their name, so no
  comment in the file names one (`Config::merge_local`, `rust/src/core/config/merge.rs`).
- A re-render changes the content hash `lean-ctx trust` pins, so a trusted file is untrusted
  again. An intact file carries no sensitive key, so nothing it sets is lost (`is_trusted_for`,
  `rust/src/core/workspace_trust.rs`).
- Any project file sets `autonomy.silent_preload` (default `true`) over the global value, even
  one that does not name it (`Config::merge_local`, `rust/src/core/config/merge.rs`).
"""
#: The anchor in ``tests._helpers.GOOD_CONTRACT`` the new bullets follow.
#: MIGRATED at CR-MDB-107 (§S3.3): the larger-category sentence is gone, so the paragraph ends at
#: the monorepo's root file.
_LEVERS_LAST_PARAGRAPH_END = "so a monorepo's root file).\n"


def good_contract() -> str:
    """``GOOD_CONTRACT`` with :data:`GOOD_CONTRACT_CONFIG` after its levers' last paragraph."""
    if GOOD_CONTRACT.count(_LEVERS_LAST_PARAGRAPH_END) != 1:
        raise AssertionError(f"fixture anchor {_LEVERS_LAST_PARAGRAPH_END!r} in GOOD_CONTRACT")
    return GOOD_CONTRACT.replace(
        _LEVERS_LAST_PARAGRAPH_END, _LEVERS_LAST_PARAGRAPH_END + "\n" + GOOD_CONTRACT_CONFIG)


class ContractProjectConfigDetectorTest(unittest.TestCase):
    """§S5 AC — :func:`contract_config_findings`, proved both ways on synthetic text, one cut
    per pin."""

    def cut(self, old: str, new: str) -> str:
        self.assertEqual(GOOD_CONTRACT_CONFIG.count(old), 1, f"cut anchor {old!r}")
        return levers_section(good_contract().replace(
            GOOD_CONTRACT_CONFIG, GOOD_CONTRACT_CONFIG.replace(old, new)))

    def test_the_good_section_has_no_finding_and_keeps_the_pinned_levers(self):
        section = levers_section(good_contract())
        self.assertEqual(contract_config_findings(section), [])
        for rule, lead_in in ((CONTRACT_LEVERS, True), (CONTRACT_NOT_STOPPED, False),
                              # MIGRATED at CR-MDB-107 (§S3.3): CONTRACT_LARGER_CATEGORY removed.
                              (CONTRACT_LEVERS_ROOT, False)):
            with self.subTest(rule=rule[0]):
                self.assertTrue(satisfying_units(section, rule, lead_in),
                                missing_report(section, rule, lead_in))

    def test_todays_section_lacks_every_new_pin(self):
        self.assertEqual(contract_config_findings(levers_section(GOOD_CONTRACT)),
                         list(CONTRACT_CONFIG_PINS))

    def test_each_pin_is_lost_by_its_one_cut(self):
        where, hazard = "where the levers are set", "the substring hazard"
        rerender, preload = "a re-render un-trusts the file", "any project file sets silent_preload"
        cases = {
            ".lean-ctx.toml": ("project root's `.lean-ctx.toml`", "project root's config file",
                               where),
            "modelb-axi init": ("`modelb-axi init` writes", "Model B writes", where),
            "the # marker": ("`#` ownership marker", "ownership marker", where),
            "modelb-axi agents": ("and `modelb-axi agents` re-renders", "and a later run re-renders",
                                  where),
            **{name: (f"`{name}`", "`other_key`", hazard) for name in OVERRIDE_HAZARD_NAMES},
            "the hazard's symbol": ("names one (`Config::merge_local`, ", "names one (", hazard),
            "the hazard's path": (", `rust/src/core/config/merge.rs`).\n- A re-render",
                                  ").\n- A re-render", hazard),
            "re-render": ("A re-render changes", "An update changes", rerender),
            "content hash": ("the content hash", "the stamp", rerender),
            "lean-ctx trust": ("`lean-ctx trust` pins", "trust pins", rerender),
            "autonomy.silent_preload": ("`autonomy.silent_preload`", "a preload switch", preload),
            "true": (" (default `true`)", "", preload),
            "its symbol": ("name it (`Config::merge_local`, ", "name it (", preload),
        }
        self.assertEqual(sum(len(rule) for rule in CONTRACT_CONFIG_PINS.values()), len(cases),
                         "one cut per pin")
        for label, (old, new, finding) in cases.items():
            with self.subTest(cut=label):
                self.assertEqual(contract_config_findings(self.cut(old, new)), [finding])

    def test_a_pin_split_across_two_bullets_bites(self):
        split = self.cut("ownership marker, and `modelb-axi agents`",
                         "ownership marker.\n- `modelb-axi agents`")
        self.assertEqual(contract_config_findings(split), ["where the levers are set"])

    def test_a_differently_cased_name_or_a_bullet_outside_the_section_bites(self):
        self.assertEqual(contract_config_findings(self.cut("`terse_agent`", "`Terse-Agent`")),
                         ["the substring hazard"])
        moved = good_contract().replace(GOOD_CONTRACT_CONFIG, "").replace(
            "## Filed requests / gaps (operational findings)\n",
            "## Filed requests / gaps (operational findings)\n\n" + GOOD_CONTRACT_CONFIG)
        self.assertEqual(contract_config_findings(levers_section(moved)),
                         list(CONTRACT_CONFIG_PINS))


class ContractProjectConfigTest(unittest.TestCase):
    """§S5 AC: ``contracts/lean-ctx.md`` § "Project-scoped levers" carries the new pins (its
    existing pins were ``tests.test_execution_knowledge_rules``', a module deleted 2026-12-19)."""

    def test_the_contracts_levers_section_records_the_scaffolded_config(self):
        text = (REPO_ROOT / CONTRACT_REL).read_text(encoding="utf-8")
        found = contract_config_findings(levers_section(text))
        self.assertEqual(found, [], f"§S5: {CONTRACT_REL} § {LEVERS_HEADING!r} lacks "
                                    f"{found!r}")


# ------------------------------------------------------------------ §S6 the guide ----

_GUIDE_WHERE = TRUST
GUIDE_NO_PARAGRAPH = f"{_GUIDE_WHERE}: no paragraph names `{CONFIG_RELPATH}` in code"
GUIDE_NO_VERB = f"{_GUIDE_WHERE}: the `{CONFIG_RELPATH}` paragraph does not name `modelb-axi agents`"
GUIDE_NO_FLAG = f"{_GUIDE_WHERE}: the `{CONFIG_RELPATH}` paragraph does not name `--force-managed`"
GUIDE_NO_TRUST_NEEDED = (f"{_GUIDE_WHERE}: the `{CONFIG_RELPATH}` paragraph does not say "
                         "`lean-ctx trust` is not needed")
GUIDE_PI_TRUST = (f"{_GUIDE_WHERE}: the `{CONFIG_RELPATH}` paragraph does not name Pi's `/trust` "
                  "as a different decision")


def _guide_paragraph_faults(block: str) -> list[str]:
    flat = normalise(block)
    out = []
    if not has_code_token(block, AGENTS_COMMAND):
        out.append(GUIDE_NO_VERB)
    if not has_code_token(block, subcommand_flag("agents", "--force-managed")):
        out.append(GUIDE_NO_FLAG)
    if not says_lean_ctx_trust_not_needed(flat):
        out.append(GUIDE_NO_TRUST_NEEDED)
    if not names_pi_trust_as_a_different_decision(flat):
        out.append(GUIDE_PI_TRUST)
    return out


def check_trust_lean_ctx_config(text: str) -> list[str]:
    """§S6 AC: a paragraph (or list item) of ``Project trust`` names ``.lean-ctx.toml``,
    ``modelb-axi agents`` and ``--force-managed`` in code; a sentence of it says ``lean-ctx trust``
    is not needed for the file, and a separate clause names Pi's ``/trust`` as a different
    decision. The closest such paragraph's faults; one fault when none names the file."""
    blocks = [b for b in _prose_blocks(_section(text, TRUST))
              if has_code_token(b, CONFIG_RELPATH)]
    if not blocks:
        return [GUIDE_NO_PARAGRAPH]
    return min((_guide_paragraph_faults(b) for b in blocks), key=len)


class GuideProjectConfigDetectorTest(unittest.TestCase):
    """§S6 AC — :func:`check_trust_lean_ctx_config`, proved both ways on
    ``conforming_guide()`` (from the deleted ``tests/test_install_guide.py``), one cut per item."""

    PARA = CONFORMING_LEAN_CTX_CONFIG

    def setUp(self):
        self.guide = conforming_guide()
        self.assertEqual(self.guide.count(self.PARA), 1, "the paragraph is in the fixture")

    def cut(self, old: str, new: str) -> str:
        self.assertEqual(self.PARA.count(old), 1, f"cut anchor {old!r}")
        return self.guide.replace(self.PARA, self.PARA.replace(old, new))

    def test_the_conforming_guide_passes(self):
        self.assertEqual(check_trust_lean_ctx_config(self.guide), [])

    def test_the_conforming_guide_without_the_paragraph_bites(self):
        self.assertEqual(check_trust_lean_ctx_config(self.guide.replace(self.PARA, "")),
                         [GUIDE_NO_PARAGRAPH])

    def test_each_item_is_lost_by_its_one_cut(self):
        cases = {
            "the file in prose": (self.cut("`.lean-ctx.toml`", ".lean-ctx.toml"),
                                  [GUIDE_NO_PARAGRAPH]),
            "the verb in prose": (self.cut("`modelb-axi agents`", "modelb-axi agents"),
                                  [GUIDE_NO_VERB]),
            "no flag": (self.cut(" unless `--force-managed`", ""), [GUIDE_NO_FLAG]),
            "a longer flag": (self.cut("`--force-managed`", "`--force-managed-x`"),
                              [GUIDE_NO_FLAG]),
            "no negation": (self.cut("It needs no `lean-ctx trust`", "It needs `lean-ctx trust`"),
                            [GUIDE_NO_TRUST_NEEDED]),
            "no Pi /trust clause": (self.cut(" and not Pi's `/trust`", ""), [GUIDE_PI_TRUST]),
            "only negation in the /trust clause": (
                self.cut("It needs no `lean-ctx trust`, which is lean-ctx's decision and not "
                         "Pi's `/trust`.",
                         "Run `lean-ctx trust`, not Pi's `/trust`: it is lean-ctx's decision."),
                [GUIDE_NO_TRUST_NEEDED]),
        }
        for label, (text, expected) in cases.items():
            with self.subTest(case=label):
                self.assertNotEqual(text, self.guide, "the cut changes the fixture")
                self.assertEqual(check_trust_lean_ctx_config(text), expected)

    def test_split_across_paragraphs_or_outside_project_trust_bites(self):
        split = self.cut("`/trust`. `modelb-axi agents`", "`/trust`.\n\n`modelb-axi agents`")
        self.assertEqual(check_trust_lean_ctx_config(split), [GUIDE_NO_VERB, GUIDE_NO_FLAG])
        moved = self.guide.replace(self.PARA, "").replace(
            f"## {WIDENING}\n", f"## {WIDENING}\n\n{self.PARA}\n")
        self.assertEqual(check_trust_lean_ctx_config(moved), [GUIDE_NO_PARAGRAPH])

    def test_the_conforming_guide_still_passes_the_policy_re_render_gate(self):
        """§S6: the policy paragraph's gate stays green beside the new paragraph."""
        self.assertEqual(check_trust_policy_rerender(self.guide), [])


class GuideProjectConfigTest(unittest.TestCase):
    """§S6 AC: the real guide's ``project-trust`` region carries the config paragraph."""

    def test_the_guides_project_trust_region_carries_the_config_paragraph(self):
        self.assertEqual(check_trust_lean_ctx_config(GUIDE.read_text(encoding="utf-8")), [])


# ------------------------------------------------------------------ §S7 Model B's own config ----


def sdist_ships(only_include: list[str], rel: str) -> bool:
    """Whether an sdist built with ``only_include`` carries the repository path ``rel``: an
    entry naming it, a directory above it, or the root."""
    return any(entry.strip("/") in ("", ".") or rel == entry.rstrip("/")
               or rel.startswith(entry.rstrip("/") + "/") for entry in only_include)


# MIGRATED at CR-MDB-094 (§S6): ModelBOwnLeanCtxConfigTest removed with its two tests of Model B's
# own committed config (test_git_tracks_the_config_at_the_repository_root and
# test_its_text_is_the_render_and_its_marker_is_intact). The render and its intact marker are
# covered by the scaffold's lean-ctx config tests (LeanCtxConfigRenderTest,
# InitWritesTheLeanCtxConfigTest, AgentsVerbPlacesTheLeanCtxConfigTest); its sdist tests remain,
# in SdistLeanCtxConfigTest.
class SdistLeanCtxConfigTest(unittest.TestCase):
    """§S7 AC (PRD D5, ruled 2026-10-29): the sdist does not ship a root ``.lean-ctx.toml``."""

    def test_the_sdist_does_not_ship_it(self):
        with (REPO_ROOT / "pyproject.toml").open("rb") as handle:
            only = tomllib.load(handle)["tool"]["hatch"]["build"]["targets"]["sdist"]["only-include"]
        self.assertFalse(sdist_ships(only, CONFIG_RELPATH), f"§S7: only-include={only!r}")

    def test_sdist_ships_both_ways(self):
        self.assertTrue(sdist_ships(["modelb_axi", CONFIG_RELPATH], CONFIG_RELPATH))
        self.assertTrue(sdist_ships(["."], CONFIG_RELPATH))
        self.assertTrue(sdist_ships(["docs/"], "docs/install-guide.md"))
        self.assertFalse(sdist_ships(["modelb_axi", ".lean-ctx", "docs/install-guide.md"],
                                     CONFIG_RELPATH))


if __name__ == "__main__":
    unittest.main()
