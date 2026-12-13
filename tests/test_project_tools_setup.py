"""A project is set up for the workflow's tools the installation recorded
(CR-MDB-045 §S4, §S5, §S8; PRD D10, amended 2026-09-27, and D5).

- §S4 — lean-ctx's project setup. The schema key ``KNOWLEDGE_CATEGORY``
  (``.env``, scope ``root+sub``, derived as ``<PROJECT_TOKEN>-workflow``,
  overridable by ``--knowledge-category``, validated as a kebab-case id) and a
  lean-ctx section in the scaffolded ``AGENTS.md`` naming the category — a
  monorepo sub-project's ``AGENTS.md`` names its own.
  MIGRATED at CR-MDB-088 (§S1, §S2): the key is unconditional — it carries no
  ``when`` — so ``init`` writes the key and the section on every lean-ctx
  verdict (``detected``, ``installed``, ``absent``, ``unknown``, unrecorded,
  an ``install.toml`` without ``[capabilities]``), and with no ``install.toml``
  at all (seen through ``--dry-run``: without ``install.toml`` a real run is
  refused before its first write, CR-MDB-033 §S1); ``--knowledge-category`` is
  always applied, with no "not applied" note. The section names the store's
  verbs (CR-MDB-088 §S2): the scoped restore repeated until it restores
  nothing, the listing, and the rewrite of the kept restored facts first.
- §S5 — the ``AGENTS.md`` capability contract lists each of the project's
  tools with its state (``present`` / ``absent`` / ``unknown``) and the
  remediation where it is not present; the Sandesh and Crucible setup tasks
  (in the root ``AGENTS.md``'s ``## Setup`` section since CR-MDB-048 §S2) name
  the tool's remediation first when it is absent.
- §S8 — the project's agents match its tools. With lean-ctx present the
  agents ``init`` and ``modelb-axi agents`` render are byte-identical to
  today's (the committed ``generator/agents/`` set, which stays unchanged).
  With lean-ctx absent or unknown — per the orchestrator's ruling of
  2026-09-27, which the spec is amended to match — every ``ctx_*`` tool is
  replaced by Pi's built-in equivalent (the allowlist is today's non-ctx
  tools, in order, plus ``bash``), and the whole rendered definition names
  no ``ctx_*`` tool and no lean-ctx instruction.

How the contract is read (§S5): each tool is a bullet whose FIRST code span
is its id (a toolchain probe: its probe name), as the contract writes it
today; a line carries exactly one state word.

Isolation (NON-NEGOTIABLE): every ``install.toml``, Pi agent dir and home is
a fixture under a per-test temp dir (the sandbox of
``tests.test_init_tool_verdicts``); a subprocess runs with ``HOME``,
``MODELB_HOME``, ``XDG_DATA_HOME`` and ``PI_CODING_AGENT_DIR`` all pinned
there. No test reads the real ``~/.local/share/modelb``, ``~/.pi`` or
``~/.crucible``.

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
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from modelb_axi import agents, scaffold
from modelb_axi.requirements import REQUIREMENTS, STACK_TOOLCHAINS
from tests import test_init_tool_verdicts as _verdicts
from tests._helpers import (
    INIT_ACRONYM,
    INIT_NAME,
    INIT_OWNER,
    INIT_STACK,
    INIT_TOKEN,
    NO_BASH_EXTENSION_REL,
    SHELL_GATE_RULE,
    InitSandboxCase,
    complete_verdicts,
    decode_axi,
    md_section,
    no_bash_extension_problems,
    one_spaced,
    parse_env_file,
    run_module,
)
from tests.pi_capability_sandbox import AGENT_DIR_ENV

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = REPO_ROOT / "modelb_axi" / "project_schema.toml"
GENERATOR_DIR = REPO_ROOT / "generator"
COMMITTED_AGENTS_DIR = GENERATOR_DIR / "agents"
STACKS_DIR = GENERATOR_DIR / "stacks"
PI_AGENTS_RELDIR = Path(".pi") / "agents"

KEY = "KNOWLEDGE_CATEGORY"
OVERRIDE_FLAG = "--knowledge-category"
TOKEN = INIT_TOKEN
DERIVED_CATEGORY = f"{TOKEN}-workflow"
SANDESH_ID = _verdicts.DERIVED_CHANNEL
STACK = INIT_STACK
PRESENT, ABSENT, UNKNOWN = _verdicts.PRESENT, _verdicts.ABSENT, _verdicts.UNKNOWN

#: Every stack with agent definitions, for the per stack x role sweeps.
AGENT_STACKS = agents.STACKS
ROLES = agents.ROLES

#: Pi's built-in tools: what an agent rendered without lean-ctx may name.
PI_BUILTIN_SHELL = "bash"

_STATE_RE = re.compile(r"\b(present|absent|unknown)\b")
_FIRST_CODE_SPAN_RE = re.compile(r"`([^`]+)`")
_HEADING_RE = re.compile(r"^(#{2,3}) (.*)$")

#: CR-MDB-088 AC-S1's runs, by lean-ctx verdict: a recorded verdict, ``None``
#: (unrecorded), ``NO_CAPS`` (an ``install.toml`` without ``[capabilities]``) and
#: ``NO_INSTALL`` (no ``install.toml``; the ``harnesses="pi"`` dev override).
NO_CAPS, NO_INSTALL = "no-caps", "no-install"
#: The runs that write: a run without ``install.toml`` is refused before its first
#: write (``scaffold._hook_scripts_root``, CR-MDB-033 §S1), so it is seen through
#: ``--dry-run`` only.
WRITTEN_VERDICTS = ("detected", "installed", "absent", "unknown", None, NO_CAPS)
EVERY_VERDICT = WRITTEN_VERDICTS + (NO_INSTALL,)
#: Each run without an override and again with one (CR-MDB-088 AC-S1).
OVERRIDES = (None, "shared-kb")

#: CR-MDB-063 §S3: the merged python3 line's remediation when a selected
#: stack's ``<stack>.python3`` state is non-present and at least as bad as the
#: row's own (ties included).
PYTHON3_DEFAULT_REMEDIATION = "uv python install --default 3.14"

#: CR-MDB-121 §S3 — the sentence the shell-gate rule replaces, whitespace collapsed.
OLD_SHELL_GAP_SENTENCE = "lean-ctx's shell is not path-checked (a known gap)."
#: CR-MDB-105 §S2.3 — the built-in-read rule the replaced sentence closed; it stands (CR-MDB-121
#: R8). Whitespace collapsed.
BUILTIN_READ_RULE = (
    "Outside the project folder, read with the built-in `read`, `grep`, `find` and `ls`."
)

# MIGRATED at CR-MDB-103 (§S3.2, §S4.2): REACH_FINDING and REACH_PATTERNS (CR-MDB-092 §S8.4: the
# scaffolded reach bullet's ctx_graph, ctx_callgraph, standard, general-purpose and tools:) are
# removed, not rewritten — a prose pin on the reach line CR-MDB-103 changes (PRD D6 2026-12-06).


# ------------------------------------------------------------------ helpers ----

def _row(requirement_id: str) -> dict:
    # MIGRATED at CR-MDB-089 (§S1): an undeclared id fails the test that names it, rather than
    # erroring with StopIteration.
    rows = [r for r in REQUIREMENTS if r["id"] == requirement_id]
    if len(rows) != 1:
        raise AssertionError(f"exactly one `{requirement_id}` requirement row expected; "
                             f"found {len(rows)}")
    return rows[0]


def _always_ids() -> list[str]:
    """Every tier-1 and tier-2 row the project always carries."""
    return [r["id"] for r in REQUIREMENTS if r["scope"] == "always"]


def _sections(text: str) -> list[tuple[str, str]]:
    """``(heading, body)`` of every level-2/3 markdown heading in ``text``;
    a body runs to the next heading of any level."""
    out: list[tuple[str, list[str]]] = []
    for line in text.splitlines():
        match = _HEADING_RE.match(line)
        if match:
            out.append((match.group(2), []))
        elif line.startswith("#"):
            out.append(("", []))
        elif out:
            out[-1][1].append(line)
    return [(h, "\n".join(body)) for h, body in out if h]


def _contract(text: str) -> str:
    found = [body for heading, body in _sections(text)
             if "capability contract" in heading.lower()]
    if len(found) != 1:
        raise AssertionError(f"exactly one capability-contract section expected; "
                             f"found {len(found)} in {text!r}")
    return found[0]


def _lean_ctx_sections(text: str) -> list[str]:
    """The body of each heading naming lean-ctx, the contract excepted."""
    return [
        f"{heading}\n{body}" for heading, body in _sections(text)
        if "lean-ctx" in heading.lower() and "capability contract" not in heading.lower()
    ]


def _bullet_units(section: str) -> list[str]:
    """Each top-level bullet of ``section``, its continuation lines joined, with the
    Markdown emphasis and code backticks dropped (one bullet is one line)."""
    units: list[list[str]] = []
    for line in section.splitlines():
        if line.startswith("- "):
            units.append([line[2:].strip()])
        elif units and line.strip() and not line.startswith("#"):
            units[-1].append(line.strip())
    return [re.sub(r"[`*]", "", " ".join(u)) for u in units]


#: CR-MDB-107 §S2.1 (AC2): the List bullet's findings, each a stable name.
LIST_LIMIT = "the listing passes limit=200"
LIST_PAGED = "a → more line names the next offset, and the listing is made again from it"
LIST_BOUND = "the category is kept to 10 facts"
LIST_SHORT = ("a listing short of its total with no → more line is reported to the user, "
              "with lean-ctx update and a session restart")
LIST_NO_EXPORT = "action=export named"
#: CR-MDB-107 §S2.2, §S4.3 (AC2, AC5): the Rewrite-first bullet's findings.
REWRITE_UPDATED = "a rewrite that changes a fact's text answers Updated"
REWRITE_CONFIRMED = ("on Confirmed, action=remove and then action=remember, which answers "
                     "Remembered")
REWRITE_OTHER = "any other answer is reported to the user"
REWRITE_RECONFIRM = "the re-confirmation of a restored fact answers Confirmed"
REWRITE_NO_EXPORT = "the Rewrite-first bullet names no export"

#: A rewrite that changes a fact's text (CR-MDB-107 §S4.3): the scope of its answer's check.
_CHANGED_TEXT = r"\bchang\w*\b[^.]{0,20}\bfact's text\b"


def list_bullet_findings(section: str, category: str) -> list[str]:
    """What the lean-ctx section's List bullet lacks of CR-MDB-107 §S2.1 (AC2), for
    ``category``: each check holds within the one bullet that lists the category with
    ``action=recall``. Empty when it carries them all; each finding is a stable name."""
    units = _bullet_units(section)
    cat = re.escape(category)
    listing = [u for u in units
               if "action=recall" in u and re.search(rf"category={cat}(?![\w-])", u)]

    def lacks(*patterns: str) -> bool:
        return not any(all(re.search(p, u) for p in patterns) for u in listing)

    findings = []
    if lacks(r"(?<![\w-])limit=200\b"):
        findings.append(LIST_LIMIT)
    if lacks(r"→ more\b[^.\n]{0,20}\boffset=", r"\bagain\b[^.]{0,30}\boffset\b"):
        findings.append(LIST_PAGED)
    if lacks(r"\b(?:kept to|at most|no more than)\s+10\s+facts\b"):
        findings.append(LIST_BOUND)
    if lacks(r"\bfewer\b[^.]{0,60}\btotal\b[^.]{0,40}\bno → more\b",
             r"\breport\w*\b[^.;:]{0,20}\bto the user\b", r"(?<![\w-])lean-ctx update\b",
             r"\brestart\b"):
        findings.append(LIST_SHORT)
    if any(re.search(r"(?<![\w-])action=export\b", u) for u in units):
        findings.append(LIST_NO_EXPORT)
    return findings


def rewrite_check_findings(section: str) -> list[str]:
    """What the lean-ctx section's Rewrite-first bullet lacks of CR-MDB-107 §S2.2 and §S4.3
    (AC2, AC5): scoped to a rewrite that changes a fact's text, it answers ``Updated``; on
    ``Confirmed``, ``action=remove`` and then ``action=remember``, which answers
    ``Remembered``; any other answer is reported to the user; the re-confirmation of a
    restored fact answers ``Confirmed``; and it names no export. Empty when it carries them
    all; each finding is a stable name."""
    units = _bullet_units(section)

    def lacks(*patterns: str) -> bool:
        return not any(all(re.search(p, u) for p in patterns) for u in units)

    findings = []
    if lacks(_CHANGED_TEXT + r"[^.]{0,40}\bUpdated\b"):
        findings.append(REWRITE_UPDATED)
    if lacks(_CHANGED_TEXT, r"\bConfirmed\b[^.]{0,80}(?<![\w-])action=remove\b[^.]{0,80}"
                            r"(?<![\w-])action=remember\b[^.]{0,60}\bRemembered\b"):
        findings.append(REWRITE_CONFIRMED)
    if lacks(_CHANGED_TEXT, r"(?i:\breport\w*)\b[^.]{0,10}\bany other answer\b[^.]{0,20}"
                            r"\bto the user\b|\bany other answer\b[^.]{0,40}\breported\b"
                            r"[^.]{0,20}\bto the user\b"):
        findings.append(REWRITE_OTHER)
    if lacks(r"(?i:\bre-?confirm\w*)\b[^.]{0,30}\brestored fact\b[^.]{0,80}\bConfirmed\b"):
        findings.append(REWRITE_RECONFIRM)
    if any(re.search(r"\brestored facts?\b.{0,160}\bbelow 30 ?%", u)
           and re.search(r"(?i)\bexport", u) for u in units):
        findings.append(REWRITE_NO_EXPORT)
    return findings


def pointer_findings(section: str, category: str) -> list[str]:
    """What the ``AGENTS.md`` lean-ctx section lacks of CR-MDB-088 §S2's bullets 2–5
    (AC-S2 "What it carries", "Order", "Roles", "The CLI"), for ``category``; empty when it
    carries them all. Each finding is a stable name."""
    units = _bullet_units(section)
    cat = re.escape(category)
    scoped_query = rf'query="?{cat}"?(?![\w-]| <key>)'

    def first(*patterns: str) -> int | None:
        for i, unit in enumerate(units):
            if all(re.search(p, unit) for p in patterns):
                return i
        return None

    findings = []
    if "ctx_knowledge" not in section:
        findings.append("ctx_knowledge")
    # MIGRATED at CR-MDB-088 (§S2): the restore selects its store with `store=facts` (amended at
    # cycle 295's VERIFY) — lean-ctx 3.11.4's restore reads `store` and ignores `category`
    # (`CtxKnowledgeTool`, rust/src/tools/registered/ctx_knowledge.rs); was `category=facts`.
    restore = first(r"action=restore", r"(?<![\w-])store=facts\b", scoped_query,
                    r"\brepeat\w*\b.{0,120}\buntil\b.{0,40}\brestores nothing\b")
    if restore is None:
        findings.append("scoped restore repeated until it restores nothing")
    if first(r"\bsubstring\b", r"\banother project", r"\bremov\w*") is None:
        findings.append("substring scope and another project's facts removed")
    # MIGRATED at CR-MDB-088 (§S2 bullet 5): the restore by key names `store=facts` too.
    if first(r"action=restore", r"(?<![\w-])store=facts\b", rf'query="{cat} <key>"') is None:
        findings.append("restore by key")
    if any(re.search(r"(?<![\w-])category=facts\b", u) for u in units):
        findings.append("category=facts named (a restore selects its store with store=facts)")
    listing = first(r"action=recall", rf"category={cat}(?![\w-])")
    if listing is None:
        findings.append("listing with action=recall")
    # MIGRATED at CR-MDB-107 (§S2.1, AC2): the "showing" and "export, and reading its file
    # prompts the user" findings (CR-MDB-088 §S2) move to the category listed whole — see
    # :func:`list_bullet_findings`.
    findings.extend(list_bullet_findings(section, category))
    # MIGRATED at CR-MDB-107 (§S4.3): the kept restored fact is rewritten with `action=remember`
    # under its key; the bullet now names `action=remember` twice, so the bare tool form no
    # longer tells the two apart (was first(r"action=remember")).
    if first(r"action=remember\b[^.;]{0,20}\bunder its key\b") is None:
        findings.append("action=remember")
    if first(r"\brestored facts?\b.{0,160}\bbelow 30 ?%") is None:
        findings.append("restored facts are those below 30% confidence")
    if first(r"\bfeedback\b.{0,40}\b(?:does not|doesn't|never)\b.{0,20}\blifts?\b"
             r".{0,60}\bthreshold\b") is None:
        findings.append("feedback does not lift a fact over the threshold")
    if restore is not None and listing is not None and restore > listing:
        findings.append("order: restore before the listing")
    rewrite_first = [
        u for u in units if re.search(r"\bbefore any other write\b", u)
        and (kept := re.search(r"\brewrit\w*\b[^.;]{0,60}\bkept\b.{0,60}action=remember", u))
        and (rest := re.search(r"\bonly then\b[^.;]{0,80}\b(?:removals?|other (?:re)?writes?)\b",
                               u))
        and kept.start() < rest.start()
    ]
    if not rewrite_first:
        findings.append("order: the kept restored facts rewritten before the other writes")
    # CR-MDB-107 §S2.2, §S4.3 (AC2, AC5): the Rewrite-first bullet checks a rewrite's answer.
    findings.extend(rewrite_check_findings(section))
    if first(r"\bTrack\b[^.]{0,20}\bnever restores?\b") is None:
        findings.append("a Track never restores")
    if first(r"\bTrack\b[^.]{0,20}\bonly lists?\b") is None:
        findings.append("a Track only lists")
    if any("lean-ctx knowledge" in u and not re.search(r"(?i)\bnever\b", u) for u in units):
        findings.append("the CLI named other than to forbid it")
    # MIGRATED at CR-MDB-090 (§S5): the section gains one bullet naming the tool form — AXI
    # commands run through `ctx_shell` with `raw=true`, a truncated run is read whole from the
    # full-output file Pi's notice names, and lean-ctx's context ledger is machine-wide: its evict
    # hints ignored, never evicted or reset.
    if first(r"(?i)\baxi\b", r"\bctx_shell\b", r"\braw=true\b",
             r"(?i)\btruncat|\bfull[- ]output\b") is None:
        findings.append("AXI commands run through ctx_shell with raw=true")
    if first(r"(?i)\bcontext ledger\b", r"\bmachine-wide\b", r"(?i)\bevict", r"(?i)\breset",
             r"(?i)\bnever\b") is None:
        findings.append("the context ledger is machine-wide: never evicted or reset")
    # MIGRATED at CR-MDB-103 (§S4.2): the reach finding (CR-MDB-092 §S7.2, §S8.4) is removed with
    # its pin.
    return findings


def _subject_lines(section: str, name: str) -> list[str]:
    """Contract bullets whose first code span is ``name``."""
    lines = []
    for line in section.splitlines():
        if not line.lstrip().startswith("- "):
            continue
        match = _FIRST_CODE_SPAN_RE.search(line)
        if match and match.group(1) == name:
            lines.append(line)
    return lines


def _frontmatter_lines(text: str) -> list[str]:
    lines = text.splitlines()
    end = lines.index("---", 1)
    return lines[1:end]


def _tools(text: str) -> list[str]:
    line = next(ln for ln in _frontmatter_lines(text) if ln.startswith("tools: "))
    return [t.strip() for t in line[len("tools: "):].split(",") if t.strip()]


def _allowed(text: str) -> list[str]:
    return [ln.strip()[:-len(": allow")] for ln in _frontmatter_lines(text)
            if ln.startswith("  ") and ln.endswith(": allow")]


def _todays_tools(stack: str, role: str) -> list[str]:
    params = agents.load_stack_params(STACKS_DIR, stack)
    return list(params["roles"][role]["tools"])


def _agent_name(stack: str, role: str) -> str:
    return f"{stack}-{role}-agent.md"


def _names_word(text: str, word: str) -> bool:
    return re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", text) is not None


def _lean_ctx_mentions(text: str) -> list[str]:
    """Every line naming a ``ctx_*`` tool, the ``lean_ctx`` tool or lean-ctx."""
    return [ln for ln in text.splitlines()
            if "ctx_" in ln or re.search(r"(?i)lean[-_]ctx", ln)]


def _tool_usage_sections(text: str) -> list[str]:
    return [body for heading, body in _sections(text)
            if heading.lower().startswith("tool usage")]


class _ProjectCase(InitSandboxCase):
    """The C1 sandbox (temp ``install.toml``, empty Pi agent dir, a home
    without Crucible's manifest) plus a verdict builder."""

    def verdicts(self, **states) -> dict:
        """Complete python-project verdicts, ``detected`` unless named:
        ``states`` maps a ``[capabilities]`` key (``_`` for ``-`` and
        ``.``: ``lean_ctx``, ``python_client``) to a verdict, or to ``None``
        to leave that key unrecorded."""
        verdicts = complete_verdicts("detected")
        by_alias = {k.replace("-", "_").replace(".", "_"): k for k in verdicts}
        for alias, verdict in states.items():
            key = by_alias[alias]
            if verdict is None:
                del verdicts[key]
            else:
                verdicts[key] = verdict
        return verdicts

    def install_for(self, verdict) -> dict:
        """Set the sandbox up for one CR-MDB-088 AC-S1 run (:data:`EVERY_VERDICT`) and
        return the extra ``init`` fields it needs."""
        install = self.modelb_home / "install.toml"
        if verdict == NO_INSTALL:
            install.unlink(missing_ok=True)
            return {"harnesses": "pi"}
        self.write_install(None if verdict == NO_CAPS else self.verdicts(lean_ctx=verdict))
        return {}

    def init_ok(self, target: Path, **fields) -> tuple[dict, str]:
        rc, axi, err = self.run_init(target, **fields)
        self.assertEqual((rc, axi.get("ok")), (0, True), f"init must succeed; stderr={err!r}")
        return axi, err

    def read(self, path: Path) -> str:
        self.assertTrue(path.is_file(), f"{path} not emitted")
        return path.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# §S4 — the KNOWLEDGE_CATEGORY key
# ---------------------------------------------------------------------------

class KnowledgeCategorySchemaEntryTest(unittest.TestCase):
    """§S4 "The key": declared once in the packaged schema with its file,
    scope, condition, derivation, override and readers."""

    def _entry(self) -> dict:
        data = tomllib.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        table = next(v for v in data.values() if isinstance(v, list))
        found = [e for e in table if e.get("name") == KEY]
        self.assertEqual(len(found), 1, f"§S4: exactly one {KEY} entry; "
                                        f"names={[e.get('name') for e in table]!r}")
        return found[0]

    def test_it_is_an_unconditional_root_and_sub_env_key_read_by_shutdown_too(self):
        # MIGRATED at CR-MDB-088 (§S1; was
        # test_it_is_a_root_and_sub_env_key_rendered_only_when_lean_ctx_is_present): the key
        # carries no `when`, keeps its other fields, and its readers gain the shutdown skill.
        entry = self._entry()
        self.assertNotIn("when", entry, f"CR-MDB-088 §S1.1: the key is unconditional; {entry!r}")
        self.assertEqual(
            (entry.get("file"), entry.get("scope"), entry.get("source"), entry.get("rule"),
             entry.get("inputs"), entry.get("override"), entry.get("validate")),
            (".env", "root+sub", "derive", "knowledge_category", ["PROJECT_TOKEN"],
             OVERRIDE_FLAG, "kebab_id"), entry)
        readers = entry.get("readers", [])
        for reader in ("modelb-axi init", "orchestration-common", "bootstrap", "shutdown"):
            with self.subTest(reader=reader):
                self.assertTrue(any(reader in r for r in readers),
                                f"CR-MDB-088 §S1.1 names {reader!r} among the readers; "
                                f"got {readers!r}")

    def test_no_packaged_schema_key_carries_a_when(self):
        """CR-MDB-088 §S1.4: the `when` mechanism stays, and no packaged key uses it."""
        data = tomllib.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        table = next(v for v in data.values() if isinstance(v, list))
        self.assertEqual(sorted(e.get("name") for e in table if "when" in e), [])

    def test_it_derives_from_the_token_and_is_overridable_by_its_flag(self):
        entry = self._entry()
        self.assertEqual((entry.get("source"), entry.get("override")),
                         ("derive", OVERRIDE_FLAG), entry)
        self.assertIn("PROJECT_TOKEN", entry.get("inputs", []), entry)

    def test_its_readers_are_init_orchestration_common_and_bootstrap(self):
        readers = self._entry().get("readers", [])
        for reader in ("modelb-axi init", "orchestration-common", "bootstrap"):
            with self.subTest(reader=reader):
                self.assertTrue(any(reader in r for r in readers),
                                f"§S4 names {reader!r} among the readers; got {readers!r}")

    def test_the_packaged_schema_loads_with_it(self):
        from modelb_axi import scaffold
        names = [e["name"] for e in scaffold.load_schema(SCHEMA_PATH)]
        self.assertEqual(names.count(KEY), 1, names)


class KnowledgeCategoryRenderedTest(_ProjectCase):
    """§S4 AC "lean-ctx present" / "absent or unknown", driven through
    ``run_init``."""

    def test_present_lean_ctx_writes_the_derived_category_into_the_root_env(self):
        self.write_install(self.verdicts())
        target = self.root / "proj"
        axi, _err = self.init_ok(target)
        text = self.read(target / ".env")
        lines = [ln for ln in text.splitlines() if ln.startswith(f"{KEY}=")]
        self.assertEqual(lines, [f"{KEY}={DERIVED_CATEGORY}"], f".env={text!r}")
        self.assertEqual((axi.get("registry") or {}).get(KEY), DERIVED_CATEGORY,
                         "the envelope's registry reports the rendered value")

    def test_installed_lean_ctx_counts_as_present(self):
        self.write_install(self.verdicts(lean_ctx="installed"))
        target = self.root / "proj"
        self.init_ok(target)
        self.assertEqual(parse_env_file(target / ".env").get(KEY), DERIVED_CATEGORY)

    def test_the_override_flag_wins_over_the_derived_value(self):
        self.write_install(self.verdicts())
        target = self.root / "proj"
        self.init_ok(target, knowledge_category="shared-kb-2")
        text = self.read(target / ".env")
        self.assertEqual([ln for ln in text.splitlines() if ln.startswith(f"{KEY}=")],
                         [f"{KEY}=shared-kb-2"], text)
        self.assertNotIn(DERIVED_CATEGORY, text)

    def test_each_monorepo_sub_project_carries_its_own_key(self):
        self.write_install(self.verdicts())
        target = self.root / "mono"
        self.init_ok(target, repo_shape="monorepo:a,b")
        self.assertEqual(parse_env_file(target / ".env").get(KEY), DERIVED_CATEGORY)
        for sub in ("a", "b"):
            with self.subTest(sub=sub):
                self.assertEqual(parse_env_file(target / sub / ".env").get(KEY),
                                 DERIVED_CATEGORY, f"§S4: {sub}/.env carries its own")

    def test_every_lean_ctx_verdict_writes_the_key_into_the_root_and_sub_env(self):
        # MIGRATED at CR-MDB-088 (§S1; was
        # test_absent_unknown_or_unrecorded_lean_ctx_writes_no_key): the key is written on
        # every verdict, the override applied, in the root and the sub `.env`; `.env.local`
        # gets none.
        for verdict in WRITTEN_VERDICTS:
            for override in OVERRIDES:
                with self.subTest(lean_ctx=verdict, knowledge_category=override):
                    fields = self.install_for(verdict)
                    target = self.root / f"proj-{verdict}-{override}"
                    axi, _err = self.init_ok(target, repo_shape="monorepo:a",
                                             knowledge_category=override, **fields)
                    expected = override or DERIVED_CATEGORY
                    for rel in (".env", "a/.env"):
                        text = self.read(target / rel)
                        self.assertEqual(
                            [ln for ln in text.splitlines() if ln.startswith(f"{KEY}=")],
                            [f"{KEY}={expected}"], f"{rel}: exactly one key line; {text!r}")
                    self.assertNotIn(KEY, self.read(target / ".env.local"), ".env.local: no key")
                    self.assertEqual((axi.get("registry") or {}).get(KEY), expected,
                                     "the envelope's registry carries the value")

    def test_a_pre_capabilities_install_toml_writes_the_key(self):
        # MIGRATED at CR-MDB-088 (§S1; was test_a_pre_capabilities_install_toml_writes_no_key).
        self.write_install(None)
        target = self.root / "proj"
        self.init_ok(target)
        self.assertEqual(parse_env_file(target / ".env").get(KEY), DERIVED_CATEGORY)

    def test_dry_run_reports_the_category_on_every_verdict_and_writes_nothing(self):
        """CR-MDB-088 AC-S1: `--dry-run` reports the value and writes nothing, on every
        verdict — no `install.toml` (the `harnesses="pi"` dev override) included."""
        for verdict in EVERY_VERDICT:
            for override in OVERRIDES:
                with self.subTest(lean_ctx=verdict, knowledge_category=override):
                    fields = self.install_for(verdict)
                    target = self.root / f"dry-{verdict}-{override}"
                    axi, _err = self.init_ok(target, repo_shape="monorepo:a", dry_run=True,
                                             knowledge_category=override, **fields)
                    self.assertEqual((axi.get("registry") or {}).get(KEY),
                                     override or DERIVED_CATEGORY, axi)
                    self.assertFalse(target.exists(), "--dry-run writes nothing")

    def test_dry_run_reports_the_category_and_writes_nothing(self):
        self.write_install(self.verdicts())
        target = self.root / "dry"
        axi, _err = self.init_ok(target, dry_run=True)
        self.assertEqual((axi.get("registry") or {}).get(KEY), DERIVED_CATEGORY, axi)
        self.assertFalse(target.exists(), "--dry-run writes nothing")


class KnowledgeCategoryValidationTest(_ProjectCase):
    """§S4 "validated as a kebab-case id": an invalid value is refused
    before anything is written, naming the key and its flag."""

    def _refused(self, target: Path, **fields) -> str:
        rc, axi, err = self.run_init(target, **fields)
        self.assertEqual((rc, axi.get("ok")), (2, False), f"stderr={err!r}")
        self.assertFalse(target.exists(), "refused before anything is written")
        return " ".join(axi.get("warnings", []))

    def test_a_non_kebab_override_is_refused_naming_the_key_and_its_flag(self):
        self.write_install(self.verdicts())
        for bad in ("Not Kebab", "under_score", "UPPER-case", "-leading", "trailing-",
                    "dot.ted"):
            with self.subTest(value=bad):
                message = self._refused(self.root / f"bad-{abs(hash(bad))}",
                                        knowledge_category=bad)
                self.assertIn(KEY, message)
                self.assertIn(OVERRIDE_FLAG, message)

    def test_a_kebab_case_override_is_accepted(self):
        self.write_install(self.verdicts())
        for good in ("kb", "shared-kb-2", "a1-b2-c3"):
            with self.subTest(value=good):
                target = self.root / f"good-{good}"
                self.init_ok(target, knowledge_category=good)
                self.assertEqual(parse_env_file(target / ".env").get(KEY), good)

    def test_a_token_that_is_not_kebab_case_still_derives_a_kebab_case_category(self):
        # MIGRATED PIN (CR-MDB-045 C5 FIX, spec amended at 06a4ca4, finding F2):
        # was ..._is_refused_only_when_lean_ctx_is_present. §S4 now normalises
        # the derived category to kebab-case, and a token accepted before this
        # CR never makes init fail.
        self.write_install(self.verdicts())
        for token, category in (("MyProj", "myproj-workflow"),
                                ("my_proj", "my-proj-workflow"),
                                ("My_Proj", "my-proj-workflow")):
            with self.subTest(token=token):
                target = self.root / f"token-{token}"
                self.init_ok(target, token=token)
                self.assertEqual(parse_env_file(target / ".env").get(KEY), category)

    def test_every_token_init_accepts_derives_a_valid_category(self):
        derive = scaffold.DERIVE_RULES["knowledge_category"]
        for token in ("MyProj", "my_proj", "My Proj", "a.b", "x--y", "_x_", "Ünï",
                      "___", "proj2", "A-B-C"):
            with self.subTest(token=token):
                category = derive(token)
                self.assertEqual(scaffold.VALIDATE_RULES["kebab_id"](category), category)
                self.assertTrue(category.endswith("workflow"), category)


class KnowledgeCategoryNotAppliedNoteTest(_ProjectCase):
    """MIGRATED at CR-MDB-088 (§S1.2): ``--knowledge-category`` is always applied, so no
    "not applied" note names it on any verdict (was: noted while lean-ctx is not present,
    CR-MDB-045 §S4 finding F3). The note itself is held on a fixture key by
    ``tests.test_init_tool_verdicts.ConditionalSchemaKeyTest``."""

    @staticmethod
    def _notes(err: str) -> list[str]:
        return [ln for ln in err.splitlines()
                if OVERRIDE_FLAG in ln and "not applied" in ln]

    def test_the_override_is_applied_with_no_note_on_every_verdict(self):
        # MIGRATED at CR-MDB-088 (§S1.2; was
        # test_the_override_without_lean_ctx_present_is_noted_as_not_applied).
        for verdict in EVERY_VERDICT:
            # No install.toml: --dry-run only (a real run is refused before its first write).
            for dry_run in ((True,) if verdict == NO_INSTALL else (False, True)):
                with self.subTest(lean_ctx=verdict, dry_run=dry_run):
                    fields = self.install_for(verdict)
                    target = self.root / f"proj-{verdict}-{dry_run}"
                    axi, err = self.init_ok(target, knowledge_category="shared-kb",
                                            dry_run=dry_run, **fields)
                    self.assertEqual(self._notes(err), [], f"stderr={err!r}")
                    self.assertEqual((axi.get("registry") or {}).get(KEY), "shared-kb", axi)

    def test_no_note_without_the_flag_on_any_verdict(self):
        # MIGRATED at CR-MDB-088 (§S1.2; was
        # test_no_note_without_the_flag_or_with_lean_ctx_present): no note on any verdict.
        for verdict in EVERY_VERDICT:
            with self.subTest(lean_ctx=verdict):
                fields = self.install_for(verdict)
                _axi, err = self.init_ok(self.root / f"no-flag-{verdict}", dry_run=True,
                                         **fields)
                self.assertEqual(self._notes(err), [], err)


class KnowledgeCategoryCliFlagTest(_ProjectCase):
    """§S4: ``--knowledge-category`` through the production entry, sandboxed."""

    def test_the_cli_override_reaches_the_env(self):
        self.write_install(self.verdicts())
        xdg = self.root / "xdg"
        xdg.mkdir()
        target = self.root / "cli-proj"
        env = {"HOME": str(self.home), "MODELB_HOME": str(self.modelb_home),
               "XDG_DATA_HOME": str(xdg), AGENT_DIR_ENV: str(self.agent_dir)}
        for name, value in env.items():
            self.assertTrue(value.startswith(str(self.root)), f"sandbox guard: {name}")
        result = run_module(
            "--yes", "init", "--name", INIT_NAME, "--token", TOKEN,
            "--acronym", INIT_ACRONYM, "--mode", "solo", "--repo-shape", "standalone",
            "--stacks", STACK, "--owner", INIT_OWNER, "--target", str(target),
            "--no-commit", "--modelb-home", str(self.modelb_home),
            OVERRIDE_FLAG, "cli-kb", env_overrides=env, timeout=180,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(parse_env_file(target / ".env").get(KEY), "cli-kb")

    def test_the_init_help_says_every_project_carries_the_key(self):
        """CR-MDB-088 §S1.6 / AC-S1 "the texts": `modelb-axi init --help`'s
        `--knowledge-category` text says every project carries the key, never "only when"."""
        from modelb_axi import cli as _cli
        parser = _cli._build_parser()
        sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
        action = next(a for a in sub.choices["init"]._actions
                      if OVERRIDE_FLAG in a.option_strings)
        text = " ".join((action.help or "").split())
        self.assertIn(KEY, text, text)
        self.assertNotRegex(text, r"(?i)\bonly when\b", f"no condition on the key; {text!r}")
        self.assertRegex(text, r"(?i)\bevery\b.{0,40}\bproject",
                         f"says every project carries the key; {text!r}")


# ---------------------------------------------------------------------------
# §S4 — the orchestrator's pointer in AGENTS.md
# ---------------------------------------------------------------------------

class LeanCtxPointerTest(_ProjectCase):
    """§S4 "The pointer": with lean-ctx present the scaffolded ``AGENTS.md``
    carries ONE lean-ctx section naming the category, telling the
    orchestrator to prefer lean-ctx's reads and shell, to keep execution
    knowledge in the store through the session's knowledge capability — never
    the ``lean-ctx knowledge`` CLI — and to load that category at bootstrap."""

    def _section(self, text: str) -> str:
        found = _lean_ctx_sections(text)
        self.assertEqual(len(found), 1, f"§S4: exactly one lean-ctx section; got {text!r}")
        return found[0]

    def test_present_lean_ctx_adds_one_section_naming_the_category_and_key(self):
        self.write_install(self.verdicts())
        target = self.root / "proj"
        self.init_ok(target)
        section = self._section(self.read(target / "AGENTS.md"))
        self.assertIn(DERIVED_CATEGORY, section)
        self.assertIn(KEY, section, "the pointer names the registry key")

    def test_the_section_carries_the_three_instructions(self):
        self.write_install(self.verdicts())
        target = self.root / "proj"
        self.init_ok(target)
        section = self._section(self.read(target / "AGENTS.md"))
        lowered = section.lower()
        for word in ("read", "shell", "knowledge", "bootstrap"):
            with self.subTest(word=word):
                self.assertIn(word, lowered, section)
        cli_lines = [ln for ln in section.splitlines() if "lean-ctx knowledge" in ln]
        self.assertTrue(cli_lines, f"§S4 names the `lean-ctx knowledge` CLI; {section!r}")
        self.assertTrue(all(re.search(r"(?i)\bnever\b", ln) for ln in cli_lines),
                        f"§S4: the CLI is named only to forbid it; {cli_lines!r}")

    def test_the_section_follows_the_override(self):
        self.write_install(self.verdicts())
        target = self.root / "proj"
        self.init_ok(target, knowledge_category="shared-kb")
        section = self._section(self.read(target / "AGENTS.md"))
        self.assertIn("shared-kb", section)
        self.assertNotIn(DERIVED_CATEGORY, section)

    def test_each_sub_project_agents_md_names_the_category_in_its_own_env(self):
        self.write_install(self.verdicts())
        target = self.root / "mono"
        self.init_ok(target, repo_shape="monorepo:a,b")
        for sub in ("a", "b"):
            with self.subTest(sub=sub):
                own = parse_env_file(target / sub / ".env").get(KEY)
                self.assertEqual(own, DERIVED_CATEGORY)
                section = self._section(self.read(target / sub / "AGENTS.md"))
                self.assertIn(own, section)

    def test_the_section_names_the_stores_verbs_scoped_restore_listing_and_rewrite_first(self):
        # MIGRATED at CR-MDB-088 (§S2 bullets 3–5; was
        # test_the_bootstrap_instruction_says_restore_then_list): the scoped restore repeated
        # until it restores nothing, the listing, and the kept restored facts rewritten first.
        self.write_install(self.verdicts())
        target = self.root / "proj"
        self.init_ok(target)
        section = self._section(self.read(target / "AGENTS.md"))
        self.assertEqual(pointer_findings(section, DERIVED_CATEGORY), [], section)

    def test_the_renderer_names_the_stores_verbs_for_its_category(self):
        """CR-MDB-088 §S2: ``scaffold._render_lean_ctx_section(category)``."""
        section = scaffold._render_lean_ctx_section("kb-render")
        self.assertEqual(len(_lean_ctx_sections(section)), 1, section)
        self.assertEqual(pointer_findings(section, "kb-render"), [], section)

    def _root_and_sub_sections(self) -> dict[str, str]:
        """The lean-ctx section of the root's and of sub-project ``a``'s ``AGENTS.md``, from
        one sandboxed monorepo ``init``."""
        self.write_install(self.verdicts())
        target = self.root / "mono"
        self.init_ok(target, repo_shape="monorepo:a")
        return {rel: self._section(self.read(target / rel)) for rel in ("AGENTS.md", "a/AGENTS.md")}

    def test_init_renders_the_list_bullet_listing_the_category_whole_root_and_sub(self):
        """CR-MDB-107 §S2.1 (AC2): the List bullet lists with ``action=recall``,
        ``category=<category>`` and ``limit=200``, lists again from the ``offset`` the
        ``→ more`` line names, keeps the category to 10 facts, and reports a listing short of
        its total with no ``→ more`` line, naming ``lean-ctx update`` and a session restart. The
        section names no ``action=export``."""
        for rel, section in self._root_and_sub_sections().items():
            with self.subTest(agents_md=rel):
                self.assertEqual(list_bullet_findings(section, DERIVED_CATEGORY), [], section)
                self.assertNotIn("action=export", section)
                listing = [u for u in _bullet_units(section) if "action=recall" in u]
                self.assertEqual(len(listing), 1, f"one bullet lists the category; {section!r}")
                self.assertIn(f"category={DERIVED_CATEGORY}", listing[0])
                self.assertIn("limit=200", listing[0])

    def test_init_renders_the_rewrite_first_bullet_checking_a_rewrites_answer_root_and_sub(self):
        """CR-MDB-107 §S2.2, §S4.3 (AC2, AC5): scoped to a rewrite that changes a fact's
        text, the Rewrite-first bullet names ``Updated``; on ``Confirmed``, ``action=remove``
        and then ``action=remember``, which must answer ``Remembered``; any other answer is
        reported to the user; the re-confirmation of a restored fact answers ``Confirmed``. It
        names no export."""
        for rel, section in self._root_and_sub_sections().items():
            with self.subTest(agents_md=rel):
                self.assertEqual(rewrite_check_findings(section), [], section)
                rewrite = [u for u in _bullet_units(section) if re.search(_CHANGED_TEXT, u)]
                self.assertEqual(len(rewrite), 1, f"one bullet checks a rewrite; {section!r}")
                for word in ("Updated", "Confirmed", "action=remove", "action=remember",
                             "Remembered"):
                    self.assertIn(word, rewrite[0])
                self.assertNotRegex(rewrite[0], r"(?i)\bexport")

    def _root_and_sub_agents_md(self) -> dict[str, str]:
        """The whole ``AGENTS.md`` of the root and of sub-project ``a``, from one sandboxed
        monorepo ``init`` with lean-ctx present."""
        self.write_install(self.verdicts())
        target = self.root / "mono"
        self.init_ok(target, repo_shape="monorepo:a")
        return {rel: self.read(target / rel) for rel in ("AGENTS.md", "a/AGENTS.md")}

    def test_init_renders_the_shell_gate_rule_in_the_lean_ctx_section_root_and_sub(self):
        """CR-MDB-121 §S3 (AC3): the tool rules ``init`` renders carry
        :data:`SHELL_GATE_RULE` exactly, once, in the lean-ctx section — compared with every
        whitespace run collapsed, as a markdown render may wrap it."""
        for rel, text in self._root_and_sub_agents_md().items():
            with self.subTest(agents_md=rel):
                section = one_spaced(self._section(text))
                self.assertEqual(section.count(SHELL_GATE_RULE), 1,
                                 f"AC3: the lean-ctx section carries the shell-gate sentence "
                                 f"once; {section!r}")
                self.assertEqual(one_spaced(text).count(SHELL_GATE_RULE), 1,
                                 f"AC3: {rel} carries the sentence nowhere else")

    def test_init_renders_no_known_gap_sentence_about_the_shell_root_and_sub(self):
        """CR-MDB-121 §S3 (AC3): the rendered ``AGENTS.md`` no longer says lean-ctx's shell is
        unchecked, the sentence matched with every whitespace run collapsed; the built-in-read
        rule it closed (CR-MDB-105 §S2.3, R8) stands."""
        for rel, text in self._root_and_sub_agents_md().items():
            with self.subTest(agents_md=rel):
                flat = one_spaced(text)
                self.assertNotIn(OLD_SHELL_GAP_SENTENCE, flat,
                                 f"AC3: {rel} still carries the known-gap sentence")
                self.assertIn(BUILTIN_READ_RULE, flat,
                              f"§S3 (R8): {rel} keeps the built-in-read rule")

    # MIGRATED at CR-MDB-103 (§S3.2, §S4.2):
    # test_the_renderer_puts_the_reach_bullet_after_the_tool_form_bullet_with_since_base
    # (CR-MDB-092 §S7.2: the reach bullet, found by its five words, general-purpose among them,
    # follows the tool-form bullet and writes since=<base>) is removed — a pin on the wording and
    # the order of the reach line CR-MDB-103 changes.

    def test_every_lean_ctx_verdict_writes_one_section_root_and_sub(self):
        # MIGRATED at CR-MDB-088 (§S1.2, §S2; was
        # test_absent_or_unknown_lean_ctx_writes_no_section): one section for every verdict,
        # root and sub, naming the category and the key and carrying §S2's bullets.
        for verdict in WRITTEN_VERDICTS:
            for override in OVERRIDES:
                with self.subTest(lean_ctx=verdict, knowledge_category=override):
                    fields = self.install_for(verdict)
                    target = self.root / f"proj-{verdict}-{override}"
                    self.init_ok(target, repo_shape="monorepo:a", knowledge_category=override,
                                 **fields)
                    expected = override or DERIVED_CATEGORY
                    for rel in ("AGENTS.md", "a/AGENTS.md"):
                        text = self.read(target / rel)
                        found = _lean_ctx_sections(text)
                        self.assertEqual(len(found), 1, f"{rel}: one lean-ctx section; {text!r}")
                        self.assertIn(expected, found[0], rel)
                        self.assertIn(KEY, found[0], rel)
                        self.assertEqual(pointer_findings(found[0], expected), [], rel)


# ---------------------------------------------------------------------------
# §S5 — the capability contract shows the project's state
# ---------------------------------------------------------------------------

class CapabilityContractStateTest(_ProjectCase):
    """§S5 AC: the contract lists each of the project's tools — every
    tier-1 and tier-2 row, the stack's ``crucible-client`` and each of its
    toolchain probes (the per-stack detail) — with its state, and the
    remediation where it is not present."""

    def assert_listed(self, section: str, name: str, state: str, remediation: str):
        lines = _subject_lines(section, name)
        self.assertTrue(lines, f"§S5: `{name}` is listed; section={section!r}")
        for line in lines:
            self.assertEqual(_STATE_RE.findall(line), [state],
                             f"§S5: `{name}` is listed as {state}: {line!r}")
            if state == PRESENT:
                self.assertNotIn(remediation, line, "no remediation for a present tool")
            else:
                self.assertIn(remediation, line, f"the remediation of `{name}`")

    def contract_for(self, verdicts: dict | None, **fields) -> str:
        self.write_install(verdicts)
        target = self.root / "proj"
        self.init_ok(target, **fields)
        return _contract(self.read(target / "AGENTS.md"))

    def test_mixed_verdicts_are_each_listed_with_their_state(self):
        # MIGRATED at CR-MDB-117 (§S1.2): no python_xmlrunner verdict — the python toolchain
        # no longer probes it; each remaining probe is listed present.
        section = self.contract_for(self.verdicts(
            dispatch="absent", sandesh_pi=None, gh="absent", jq="unknown",
            python_client="absent"))
        expected: dict[str, str] = dict.fromkeys(_always_ids(), PRESENT)
        expected.update({"dispatch": ABSENT, "sandesh-pi": UNKNOWN, "gh": ABSENT,
                         "jq": UNKNOWN})
        for rid, state in expected.items():
            with self.subTest(tool=rid):
                self.assert_listed(section, rid, state, _row(rid)["remediation"])
        with self.subTest(tool="crucible-client"):
            self.assert_listed(section, "crucible-client", ABSENT,
                               _row("crucible-client")["remediation"])
        for probe in STACK_TOOLCHAINS[STACK]:
            with self.subTest(probe=probe["name"]):
                self.assert_listed(section, probe["name"], PRESENT, probe["remediation"])

    def test_everything_present_lists_no_remediation_at_all(self):
        section = self.contract_for(self.verdicts())
        for rid in _always_ids() + ["crucible-client"]:
            with self.subTest(tool=rid):
                self.assert_listed(section, rid, PRESENT, _row(rid)["remediation"])
        remediations = {r["remediation"] for r in REQUIREMENTS}
        remediations |= {p["remediation"] for p in STACK_TOOLCHAINS[STACK]}
        self.assertEqual(sorted(r for r in remediations if r in section), [],
                         f"§S5: nothing to remediate; section={section!r}")

    def test_a_pre_capabilities_install_lists_the_unrecorded_tools_as_unknown(self):
        section = self.contract_for(None)
        # MIGRATED at CR-MDB-047 C1 RED (§S1): watcher -> worktree, + direnv.
        # MIGRATED at CR-MDB-089 (§S1): the processes and web-search rows are unrecorded too.
        # MIGRATED at CR-MDB-095 (§S4.6): the code-intelligence row is unrecorded too.
        # MIGRATED at CR-MDB-100 (§S5.1): the git-flow row is unrecorded too.
        for rid in ("dispatch", "lean-ctx", "permissions", "worktree", "sandesh-pi",
                    "processes", "web-search", "code-intelligence",
                    "bash", "gh", "git-flow", "jq", "direnv", "crucible-client"):
            with self.subTest(tool=rid):
                self.assert_listed(section, rid, UNKNOWN, _row(rid)["remediation"])
        # MIGRATED at CR-MDB-063 C1 RED (§S3): the python3 row and python.python3 are
        # both unrecorded — a tie of two unknowns — so the merged line names
        # `uv python install --default 3.14`, not the row's `uv python install 3.14`.
        with self.subTest(tool="python3"):
            self.assert_listed(section, "python3", UNKNOWN, PYTHON3_DEFAULT_REMEDIATION)
        for rid in ("uv", "sandesh", "crucible"):
            with self.subTest(tool=rid):
                self.assert_listed(section, rid, PRESENT, _row(rid)["remediation"])

    def test_an_installation_that_did_not_record_git_flow_lists_it_unknown(self):
        """CR-MDB-100 §S5.1: every ``init`` of an installation that did not record git-flow
        gains a capability-contract line for it, as for ``gh``: `` `git-flow` (recommended):
        unknown — <remediation> ``; recorded, it reads its state."""
        remediation = _row("git-flow")["remediation"]
        for verdict, state in ((None, UNKNOWN), ("absent", ABSENT), ("detected", PRESENT)):
            with self.subTest(verdict=verdict):
                section = self._contract_at(self.verdicts(git_flow=verdict),
                                            f"proj-git-flow-{verdict}")
                tail = "" if state == PRESENT else f" — {remediation}"
                self.assertEqual(_subject_lines(section, "git-flow"),
                                 [f"- `git-flow` (recommended): {state}{tail}"],
                                 f"section={section!r}")

    def test_the_processes_and_web_search_lines_carry_their_policy_state_and_remediation(self):
        """CR-MDB-089 §S1 "init": a contract line per new id, `` `<id>` (recommended):
        <state> ``, plus the remediation when the package is not detected."""
        section = self.contract_for(self.verdicts(processes="absent", web_search="detected"))
        cases = (("processes", ABSENT, "pi install npm:@mjakl/pi-processes"),
                 ("web-search", PRESENT, "pi install npm:@ollama/pi-web-search"))
        for rid, state, remediation in cases:
            with self.subTest(tool=rid):
                lines = _subject_lines(section, rid)
                self.assertEqual(len(lines), 1, f"one `{rid}` line; section={section!r}")
                self.assertTrue(lines[0].lstrip().startswith(f"- `{rid}` (recommended): {state}"),
                                f"CR-MDB-089 §S1: `{rid}` (recommended): {state}; {lines[0]!r}")
                self.assert_listed(section, rid, state, remediation)

    def test_unrecorded_or_unknown_processes_and_web_search_lines_read_unknown(self):
        """CR-MDB-089 §S1 "init on an older installation": the two lines read ``unknown``,
        with their remediations, until the installer is re-run."""
        section = self.contract_for(self.verdicts(processes=None, web_search="unknown"))
        for rid, remediation in (("processes", "pi install npm:@mjakl/pi-processes"),
                                 ("web-search", "pi install npm:@ollama/pi-web-search")):
            with self.subTest(tool=rid):
                self.assert_listed(section, rid, UNKNOWN, remediation)

    def _contract_at(self, verdicts: dict, name: str) -> str:
        """:meth:`contract_for` into a fresh target ``name`` (several runs per test)."""
        self.write_install(verdicts)
        target = self.root / name
        self.init_ok(target)
        return _contract(self.read(target / "AGENTS.md"))

    def test_the_code_intelligence_line_carries_its_policy_state_and_remediation(self):
        """CR-MDB-095 §S1.2 (AC2, §S4.6): a contract line `` `code-intelligence`
        (recommended): <state> ``, plus ``pi install npm:pi-lens`` when pi-lens is not
        detected."""
        for verdict, state in (("absent", ABSENT), ("detected", PRESENT), (None, UNKNOWN)):
            with self.subTest(verdict=verdict):
                section = self._contract_at(self.verdicts(code_intelligence=verdict),
                                            f"proj-{verdict}")
                lines = _subject_lines(section, "code-intelligence")
                self.assertEqual(len(lines), 1, f"one line; section={section!r}")
                self.assertTrue(
                    lines[0].lstrip().startswith(f"- `code-intelligence` (recommended): {state}"),
                    lines[0])
                self.assert_listed(section, "code-intelligence", state, "pi install npm:pi-lens")

    def test_the_no_mistakes_output_line_appears_only_with_a_recorded_verdict(self):
        """CR-MDB-095 §S1.6 (AC7): with a recorded verdict the contract has one
        ``no-mistakes-output`` line — present, or absent with the remediation; with none
        (no-mistakes absent, or another agent) it has no line at all."""
        remediation = _row("no-mistakes-output")["remediation"]
        for verdict, state in (("absent", ABSENT), ("detected", PRESENT), (None, None)):
            with self.subTest(verdict=verdict):
                verdicts = self.verdicts()
                if verdict is not None:
                    verdicts["no-mistakes-output"] = verdict
                section = self._contract_at(verdicts, f"nm-{verdict}")
                lines = _subject_lines(section, "no-mistakes-output")
                if state is None:
                    self.assertEqual(lines, [], f"§S1.6: no line; section={section!r}")
                    self.assertNotIn(remediation, section)
                    # Bites: the CR-MDB-095 contract is rendered (pi-lens's line is there).
                    self.assertEqual(len(_subject_lines(section, "code-intelligence")), 1)
                else:
                    self.assertEqual(len(lines), 1, f"one line; section={section!r}")
                    self.assert_listed(section, "no-mistakes-output", state, remediation)

    def test_only_the_projects_stacks_are_listed(self):
        section = self.contract_for(self.verdicts())
        for stack, probes in STACK_TOOLCHAINS.items():
            if stack == STACK:
                continue
            for probe in probes:
                if probe["name"] in {p["name"] for p in STACK_TOOLCHAINS[STACK]}:
                    continue
                with self.subTest(stack=stack, probe=probe["name"]):
                    self.assertEqual(_subject_lines(section, probe["name"]), [])

    def test_each_tool_appears_once(self):
        # Finding F4 (\u00a7S5 "each tool appears once"): a tier-2 row and a
        # stack toolchain probe for the same tool (`python3`) are one line.
        section = self.contract_for(self.verdicts())
        names = [m.group(1) for ln in section.splitlines() if ln.lstrip().startswith("- ")
                 for m in [_FIRST_CODE_SPAN_RE.search(ln)] if m]
        doubled = sorted({n for n in names if names.count(n) > 1})
        self.assertEqual(doubled, [], f"\u00a7S5: each tool once; section={section!r}")

    def test_the_merged_line_carries_the_worse_state(self):
        section = self.contract_for(self.verdicts(python_python3="absent"))
        self.assertEqual(len(_subject_lines(section, "python3")), 1, section)
        # MIGRATED at CR-MDB-063 C1 RED (§S3): python.python3 is absent, worse than
        # the present row, so the line names `uv python install --default 3.14`.
        self.assert_listed(section, "python3", ABSENT, PYTHON3_DEFAULT_REMEDIATION)


class SetupTasksNameRemediationTest(_ProjectCase):
    """§S5: the identity section's Sandesh project and the setup tasks stay;
    where Sandesh or Crucible is absent, its setup task first names the tool's
    remediation.

    MIGRATED at CR-MDB-048 C2 RED (§S2): the setup tasks moved from the queue
    README into the root ``AGENTS.md``'s ``## Setup`` section, with the same
    absent-tool remediations; ``init`` writes no queue README. Each test keeps
    its id and its intent against the new location."""

    def _setup_section(self, target: Path) -> str:
        self.assertFalse((target / "docs" / "changes" / "README.md").exists(),
                         "CR-MDB-048 §S2: init writes no queue README")
        section = md_section(self.read(target / "AGENTS.md"), "## Setup")
        self.assertTrue(section, "CR-MDB-048 §S2: the root AGENTS.md carries a ## Setup section")
        return section

    def _setup_task(self, target: Path, anchor: str) -> str:
        # MIGRATED at CR-MDB-057 C1 RED (§S3): the project-meta task, directly after the
        # registration task, names the CRUCIBLE_PROJECT_KEY it does not mirror; it is not a
        # setup task for the key, so it is left out of the anchor's one-task count.
        section = self._setup_section(target)
        lines = [ln for ln in section.splitlines()
                 if anchor in ln and ln.startswith("- ") and "project-meta" not in ln]
        self.assertEqual(len(lines), 1, f"one setup task names {anchor!r}; Setup={section!r}")
        return lines[0]

    def test_an_absent_crucible_puts_its_remediation_first_in_the_registration_task(self):
        remediation = _row("crucible")["remediation"]
        self.write_install(self.verdicts(crucible="absent"))
        target = self.root / "proj"
        self.init_ok(target)
        task = self._setup_task(target, "CRUCIBLE_PROJECT_KEY")
        self.assertIn(remediation, task)
        self.assertLess(task.index(remediation), task.index("CRUCIBLE_PROJECT_KEY"),
                        f"§S5: the remediation comes first; {task!r}")

    def test_a_present_crucible_task_names_no_remediation(self):
        self.write_install(self.verdicts())
        target = self.root / "proj"
        self.init_ok(target)
        self._setup_task(target, "CRUCIBLE_PROJECT_KEY")
        text = self._setup_section(target)
        self.assertNotIn(_row("crucible")["remediation"], text)
        self.assertNotIn(_row("sandesh")["remediation"], text)

    def test_an_absent_sandesh_puts_its_remediation_first_in_the_sandesh_task(self):
        remediation = _row("sandesh")["remediation"]
        self.write_install(self.verdicts(sandesh="absent"))
        target = self.root / "proj"
        self.init_ok(target, mode="multi:2")
        anchor = f"`Mainline - {SANDESH_ID}`"
        task = self._setup_task(target, anchor)
        self.assertIn(remediation, task)
        self.assertLess(task.index(remediation), task.index(anchor), task)
        text = self._setup_section(target)
        self.assertNotIn(_row("crucible")["remediation"], text,
                         "a present Crucible's task is unchanged")
        # MIGRATED at CR-MDB-125 (§S1): the Sandesh project and address are one identity bullet,
        # in a form the spec leaves open (pinned by tests.test_scaffold's
        # ScaffoldedAgentsMdMergedBulletsTest); was the literal "- Sandesh project: `<id>`".
        identity = md_section(self.read(target / "AGENTS.md"), "## Identity & naming")
        pointers = [ln for ln in identity.splitlines() if ln.startswith("- ")
                    and f"`{SANDESH_ID}`" in ln and "SANDESH_PROJECT" in ln]
        self.assertEqual(len(pointers), 1,
                         f"§S5: the identity section's Sandesh pointer stays; {identity!r}")

    def test_a_present_sandesh_task_names_no_remediation(self):
        self.write_install(self.verdicts())
        target = self.root / "proj"
        self.init_ok(target, mode="multi:2")
        task = self._setup_task(target, f"`Mainline - {SANDESH_ID}`")
        self.assertNotIn(_row("sandesh")["remediation"], task)


# ---------------------------------------------------------------------------
# §S8 — the project's agents match its tools
# ---------------------------------------------------------------------------

class _AgentsCase(_ProjectCase):
    """What an agent rendered for a present / absent lean-ctx is."""

    def assert_todays_form(self, agents_dir: Path, stacks=AGENT_STACKS):
        for stack in stacks:
            for role in ROLES:
                name = _agent_name(stack, role)
                with self.subTest(agent=name):
                    self.assertEqual(
                        (agents_dir / name).read_bytes(),
                        (COMMITTED_AGENTS_DIR / name).read_bytes(),
                        f"§S8: with lean-ctx present {name} is byte-identical to today's")

    def assert_builtin_form(self, agents_dir: Path, stacks=AGENT_STACKS):
        for stack in stacks:
            for role in ROLES:
                name = _agent_name(stack, role)
                with self.subTest(agent=name):
                    text = (agents_dir / name).read_text(encoding="utf-8")
                    todays = _todays_tools(stack, role)
                    tools = _tools(text)
                    self.assertEqual([t for t in tools if t != PI_BUILTIN_SHELL],
                                     [t for t in todays if not t.startswith("ctx_")],
                                     "today's non-ctx tools, in order")
                    self.assertEqual(tools.count(PI_BUILTIN_SHELL), 1,
                                     f"ruling: `bash` replaces ctx_shell; tools={tools!r}")
                    self.assertIn(PI_BUILTIN_SHELL, _allowed(text), "bash is allowed")
                    self.assertEqual(_lean_ctx_mentions(text), [],
                                     "ruling: no ctx_* tool and no lean-ctx instruction "
                                     "anywhere in the definition")
                    usage = _tool_usage_sections(text)
                    self.assertEqual(len(usage), 1, "one tool-usage section")
                    for tool in ("read", "grep", PI_BUILTIN_SHELL):
                        self.assertTrue(_names_word(usage[0], tool),
                                        f"the section names the built-in `{tool}`; "
                                        f"{usage[0]!r}")
                    self.assertEqual(agents.ownership_state(text), agents.OWNED_INTACT,
                                     "still an owned, re-renderable definition")


class InitRendersAgentsForItsToolsTest(_AgentsCase):
    """§S8 AC through ``run_init``, for every stack x role."""

    ALL_STACKS = ",".join(AGENT_STACKS)

    def test_present_lean_ctx_renders_todays_agents(self):
        self.write_install(self.verdicts())
        target = self.root / "proj"
        self.init_ok(target, stacks=self.ALL_STACKS)
        self.assert_todays_form(target / PI_AGENTS_RELDIR)

    def test_absent_lean_ctx_renders_agents_for_the_builtin_tools(self):
        self.write_install(self.verdicts(lean_ctx="absent"))
        target = self.root / "proj"
        self.init_ok(target, stacks=self.ALL_STACKS)
        self.assert_builtin_form(target / PI_AGENTS_RELDIR)

    def test_unknown_lean_ctx_renders_agents_for_the_builtin_tools(self):
        for verdict in ("unknown", None):
            with self.subTest(lean_ctx=verdict):
                self.write_install(self.verdicts(lean_ctx=verdict))
                target = self.root / f"proj-{verdict}"
                self.init_ok(target, stacks=self.ALL_STACKS)
                self.assert_builtin_form(target / PI_AGENTS_RELDIR)

    def test_a_pre_capabilities_install_renders_agents_for_the_builtin_tools(self):
        self.write_install(None)
        target = self.root / "proj"
        self.init_ok(target)
        self.assert_builtin_form(target / PI_AGENTS_RELDIR, stacks=(STACK,))


class AgentsVerbRendersForItsToolsTest(_AgentsCase):
    """§S8 AC through ``modelb-axi agents``: the verb reads the lean-ctx
    verdict from ``install.toml`` each time it runs."""

    def _agents_verb(self, target: Path) -> subprocess.CompletedProcess:
        xdg = self.root / "xdg"
        xdg.mkdir(exist_ok=True)
        env = dict(os.environ)
        existing = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = str(REPO_ROOT) + (os.pathsep + existing if existing else "")
        env.update({"HOME": str(self.home), "MODELB_HOME": str(self.modelb_home),
                    "XDG_DATA_HOME": str(xdg), AGENT_DIR_ENV: str(self.agent_dir)})
        for name in ("HOME", "MODELB_HOME", "XDG_DATA_HOME", AGENT_DIR_ENV):
            self.assertTrue(env[name].startswith(str(self.root)), f"sandbox guard: {name}")
        return subprocess.run(
            [sys.executable, "-m", "modelb_axi", "--modelb-home", str(self.modelb_home),
             "agents"],
            cwd=str(target), capture_output=True, text=True, timeout=120,
            stdin=subprocess.DEVNULL, env=env,
        )

    def test_the_verb_follows_the_recorded_verdict_both_ways(self):
        self.write_install(self.verdicts())
        target = self.root / "proj"
        self.init_ok(target)
        agents_dir = target / PI_AGENTS_RELDIR
        self.assert_todays_form(agents_dir, stacks=(STACK,))

        self.write_install(self.verdicts(lean_ctx="absent"))
        result = self._agents_verb(target)
        self.assertEqual(result.returncode, 0, result.stderr)
        axi = decode_axi(result.stdout)
        # MIGRATED at CR-MDB-077 (§S3): the verb re-renders the permission policy beside the
        # agents, so the policy init wrote for lean-ctx present is rewritten for absent and
        # `written` gains its path (was: the four definitions only).
        # MIGRATED at CR-MDB-103 (§S2.2): and the general-purpose definition, re-rendered
        # in its built-in form.
        # MIGRATED at CR-MDB-103 (§S4.3; PRD D6 2026-12-06: no exact lists): the exact written set
        # is loosened to presence and absence — every phase agent of the stack, general-purpose.md
        # and the policy are listed, and no other agent definition is.
        written = axi.get("written", [])
        definitions = {*(str(PI_AGENTS_RELDIR / _agent_name(STACK, r)) for r in ROLES),
                       str(PI_AGENTS_RELDIR / "general-purpose.md")}
        self.assertEqual(
            ({*definitions, str(POLICY_REL)} - set(written)), set(),
            f"every definition and the policy are re-rendered; stdout={result.stdout!r}")
        self.assertEqual(
            sorted(p for p in written
                   if Path(p).parent == PI_AGENTS_RELDIR and p not in definitions), [],
            f"no unexpected agent definition is written; stdout={result.stdout!r}")
        self.assert_builtin_form(agents_dir, stacks=(STACK,))

        self.write_install(self.verdicts())
        result = self._agents_verb(target)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_todays_form(agents_dir, stacks=(STACK,))


class CanonicalAgentsKeepTheLeanCtxFormTest(unittest.TestCase):
    """§S8 "``generator/agents/`` … keeps the lean-ctx form" — a regression
    pin (passes today): it fails if the committed canonical set is rendered
    in the built-in form."""

    def test_every_committed_definition_keeps_ctx_shell_and_the_lean_ctx_section(self):
        for stack in AGENT_STACKS:
            for role in ROLES:
                name = _agent_name(stack, role)
                with self.subTest(agent=name):
                    text = (COMMITTED_AGENTS_DIR / name).read_text(encoding="utf-8")
                    self.assertIn("ctx_shell", _tools(text))
                    self.assertNotIn(PI_BUILTIN_SHELL, _tools(text))
                    headings = [h for h, _ in _sections(text)
                                if h.lower().startswith("tool usage")]
                    self.assertEqual(len(headings), 1, headings)
                    self.assertIn("lean-ctx", headings[0])


# ---------------------------------------------------------------------------
# VERIFY findings (CR-MDB-045 C5 FIX; spec amended at 06a4ca4)
# ---------------------------------------------------------------------------

#: A lean-ctx tool or instruction named in a scaffolded file.
_LEAN_CTX_NAME_RE = re.compile(r"ctx_|(?i:lean[-_]ctx)")
POLICY_REL = Path(".pi") / "extensions" / "pi-permission-system" / "config.json"
#: The policy maps whose keys are path patterns, not tools (CR-MDB-105 §S2.1).
_PATH_PATTERN_MAPS = ("external_directory_read", "external_directory_write")


class ProjectPolicyMatchesToolsTest(_ProjectCase):
    """\u00a7S8 "The permission policy" (finding a): with lean-ctx absent or
    unknown the project's Pi permission policy allows ``bash`` and names no
    ``ctx_*`` tool; with lean-ctx present it allows the lean-ctx tools less the
    ask-set's wrapping tools, and ``bash`` (CR-MDB-121 §S1)."""

    def _policy(self, verdict, name: str) -> tuple[str, dict]:
        self.write_install(self.verdicts(lean_ctx=verdict) if verdict != "no-caps" else None)
        target = self.root / name
        self.init_ok(target)
        text = self.read(target / POLICY_REL)
        body = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("//"))
        return text, json.loads(body)["permission"]

    def test_absent_or_unknown_lean_ctx_allows_bash_and_names_no_ctx_tool(self):
        dispatch = set(_row("dispatch")["tools"])
        for verdict in ("absent", "unknown", None, "no-caps"):
            with self.subTest(lean_ctx=verdict):
                text, permission = self._policy(verdict, f"proj-{verdict}")
                self.assertEqual(permission.get(PI_BUILTIN_SHELL), "allow", permission)
                # MIGRATED at CR-MDB-105 (§S2.1): the check looks at tool keys — the
                # permission map's keys and any per-tool map's keys — never at the path
                # patterns under external_directory_read/_write, since a read folder such as
                # ~/.local/share/lean-ctx/archives is not a lean-ctx tool.
                tool_keys = list(permission)
                for key, value in permission.items():
                    if isinstance(value, dict) and key not in _PATH_PATTERN_MAPS:
                        tool_keys.extend(value)
                named = [k for k in tool_keys if _LEAN_CTX_NAME_RE.search(k)]
                self.assertEqual(named, [], text)
                allowed = {k for k, v in permission.items() if v == "allow"}
                self.assertTrue(dispatch <= allowed, "the dispatch tools stay allowed")
                self.assertEqual(permission.get("*"), "ask")

    def test_present_lean_ctx_keeps_todays_policy(self):
        _text, permission = self._policy("detected", "proj")
        # MIGRATED at CR-MDB-121 (§S1): ctx_call, lean_ctx and ctx_execute join the ask-set (R5),
        # and the lean-ctx rendering allows bash (R3), which the shell gate makes decide
        # ctx_shell's commands.
        wrapping = ("ctx_call", "lean_ctx", "ctx_execute")
        for tool in _row("lean-ctx")["tools"]:
            if tool in wrapping:
                self.assertNotIn(tool, permission, tool)
            else:
                self.assertEqual(permission.get(tool), "allow", tool)
        self.assertEqual(permission.get(PI_BUILTIN_SHELL), "allow")


# ---------------------------------------------------------------------------
# CR-MDB-121 §S2 (AC2) — the owned extension that removes Pi's `bash`
# ---------------------------------------------------------------------------

class InitPlacesTheNoBashExtensionTest(_ProjectCase):
    """CR-MDB-121 §S2: ``init`` places the owned ``.pi/extensions/`` extension that removes Pi's
    ``bash`` in a lean-ctx project, reporting it in ``emitted``, and never without lean-ctx."""

    def test_with_lean_ctx_init_places_the_owned_extension_and_reports_it_emitted(self):
        self.write_install(self.verdicts())
        target = self.root / "proj"
        axi, _ = self.init_ok(target)
        text = self.read(target / NO_BASH_EXTENSION_REL)
        self.assertEqual(no_bash_extension_problems(text), [],
                         "§S2: Model B's marker over a body that removes exactly bash")
        self.assertEqual((axi.get("emitted") or []).count(NO_BASH_EXTENSION_REL), 1,
                         f"§S2: init reports the extension it wrote; axi={axi!r}")

    def test_without_lean_ctx_init_places_no_extension(self):
        for verdict in ("absent", "unknown", None, NO_CAPS):
            with self.subTest(lean_ctx=verdict):
                self.write_install(None if verdict == NO_CAPS else self.verdicts(lean_ctx=verdict))
                target = self.root / f"proj-{verdict}"
                axi, _ = self.init_ok(target)
                self.assertTrue((target / ".pi" / "agents").is_dir(),
                                "fixture precondition: a Pi project was rendered")
                self.assertFalse((target / NO_BASH_EXTENSION_REL).exists(),
                                 "§S2: without lean-ctx init places no extension")
                self.assertNotIn(NO_BASH_EXTENSION_REL, axi.get("emitted") or [])


#: The observer the Pi session test loads with ``-e``: a command that writes the session's
#: active tools, as JSON, to the file ``MDB_TOOLS_OUT`` names (a test fixture, never rendered).
_ACTIVE_TOOLS_OBSERVER = """\
import { writeFileSync } from "node:fs";
export default function (pi) {
  pi.registerCommand("mdb-active-tools", {
    description: "test observer: write the active tools",
    handler: async () => {
      writeFileSync(process.env.MDB_TOOLS_OUT, JSON.stringify(pi.getActiveTools()));
    },
  });
}
"""

#: The observer for a tools change after ``session_start``: a command that re-adds ``bash`` with
#: ``setActiveTools``, as pi-subagents sets a child's tools, and an ``agent_start`` handler that
#: writes the tools the agent starts with (FIX 443, VERIFY F2; a test fixture, never rendered).
_READD_BASH_OBSERVER = """\
import { writeFileSync } from "node:fs";
export default function (pi) {
  pi.registerCommand("mdb-add-bash", {
    description: "test fixture: re-add bash to the active tools",
    handler: async () => {
      pi.setActiveTools([...pi.getActiveTools(), "bash"]);
    },
  });
  pi.on("agent_start", async () => {
    writeFileSync(process.env.MDB_TOOLS_OUT, JSON.stringify(pi.getActiveTools()));
  });
}
"""

#: A model for the agent to start with: a provider whose URL is port 9, which ``fetch`` refuses
#: as a bad port, so the agent starts and its request fails without a socket being opened.
_UNREACHABLE_MODELS = {"providers": {"fake": {
    "baseUrl": "http://127.0.0.1:9/v1", "api": "openai-completions", "apiKey": "x",
    "models": [{"id": "m"}]}}}


class PiSessionDropsBashWithTheExtensionTest(_ProjectCase):
    """CR-MDB-121 §S2 (AC2): "a Pi session in a trusted sandbox project with the extension
    lists no ``bash``". The extension ``init`` renders for a lean-ctx project is copied into a
    fresh project, trusted in a temp ``PI_CODING_AGENT_DIR``, and a real ``pi --mode rpc``
    session runs there, offline, with no session file, MCP, skills, context files, prompt
    templates or themes, and a sandbox ``HOME``. A fixture observer extension (``-e``) registers
    a command that writes ``getActiveTools()``; the session's active tools are the same
    session's without the extension, less ``bash`` alone. No fake can prove it: the point is
    that Pi itself loads the file and honours ``setActiveTools``. Skips in ``setUpClass`` when
    ``pi`` or ``node`` is absent, as the loader-driven classes of ``test_pi_hook_runtime`` do."""

    #: The ``pi`` binary on ``PATH``, resolved in ``setUpClass``.
    pi_bin: str = ""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        found = {tool: shutil.which(tool) for tool in ("node", "pi")}
        for tool, path in found.items():
            if path is None:
                raise unittest.SkipTest(
                    f"pi session test: {tool} is not installed (no `{tool}` on PATH)")
        cls.pi_bin = str(found["pi"])

    def session_tools(self, project: Path, name: str, *, observer_src: str = _ACTIVE_TOOLS_OBSERVER,
                      messages: tuple = ("/mdb-active-tools",), models: dict | None = None,
                      extra_args: tuple = ()) -> list:
        """The active tools of a Pi session in ``project``, trusted in a fresh agent dir, as
        ``observer_src`` writes them after ``messages`` are prompted in turn."""
        agent_dir = self.root / f"{name}-agent"
        home = self.root / f"{name}-home"
        observer = self.root / f"{name}-observer" / "observer.ts"
        out = self.root / f"{name}-tools.json"
        for directory in (agent_dir, home, observer.parent):
            directory.mkdir(parents=True)
        observer.write_text(observer_src, encoding="utf-8")
        (agent_dir / "trust.json").write_text(json.dumps({str(project): True}) + "\n",
                                               encoding="utf-8")
        if models is not None:
            (agent_dir / "models.json").write_text(json.dumps(models) + "\n", encoding="utf-8")
        env = {"PATH": os.environ.get("PATH", ""), "HOME": str(home),
               AGENT_DIR_ENV: str(agent_dir), "PI_OFFLINE": "1", "MDB_TOOLS_OUT": str(out)}
        for key in ("HOME", AGENT_DIR_ENV, "MDB_TOOLS_OUT"):
            self.assertTrue(env[key].startswith(str(self.root)), f"sandbox guard: {key}")
        result = subprocess.run(
            [self.pi_bin, "--mode", "rpc", "--no-session", "--offline", "--no-mcp",
             "--no-skills", "--no-context-files", "--no-prompt-templates", "--no-themes",
             *extra_args, "-e", str(observer)],
            cwd=str(project), env=env, capture_output=True, text=True, timeout=120,
            input="".join(json.dumps({"type": "prompt", "message": m}) + "\n" for m in messages),
        )
        responses = [json.loads(line) for line in result.stdout.splitlines()
                     if line.startswith("{")]
        self.assertEqual([(r.get("command"), r.get("success")) for r in responses
                          if r.get("type") == "response"], [("prompt", True)] * len(messages),
                         f"the observer command ran; rc={result.returncode} "
                         f"stdout={result.stdout!r} stderr={result.stderr!r}")
        self.assertTrue(out.is_file(), f"the observer wrote the tools; stderr={result.stderr!r}")
        return json.loads(out.read_text(encoding="utf-8"))

    def test_a_trusted_session_with_the_extension_lists_no_bash_and_keeps_read(self):
        self.write_install(self.verdicts())
        rendered = self.root / "rendered"
        self.init_ok(rendered)
        text = self.read(rendered / NO_BASH_EXTENSION_REL)

        control = self.root / "control"
        control.mkdir()
        before = self.session_tools(control, "control")
        self.assertIn("bash", before, "fixture precondition: without the extension Pi has bash")

        project = self.root / "pi-project"
        (project / NO_BASH_EXTENSION_REL).parent.mkdir(parents=True)
        (project / NO_BASH_EXTENSION_REL).write_text(text, encoding="utf-8")
        tools = self.session_tools(project, "session")
        self.assertNotIn("bash", tools, "AC2: the session lists no bash")
        self.assertIn("read", tools, "AC2: read stays")
        self.assertEqual(tools, [t for t in before if t != "bash"],
                         "§S2: the extension removes exactly bash")

    def test_bash_re_added_after_session_start_is_gone_when_the_agent_starts(self):
        """VERIFY F2 (FIX 443): pi-subagents sets a child's tools after ``session_start``, so a
        later ``setActiveTools`` that re-adds ``bash`` is removed again at
        ``before_agent_start``: the agent starts without it, the rest kept."""
        self.write_install(self.verdicts())
        rendered = self.root / "rendered"
        self.init_ok(rendered)
        project = self.root / "pi-project"
        (project / NO_BASH_EXTENSION_REL).parent.mkdir(parents=True)
        (project / NO_BASH_EXTENSION_REL).write_text(
            self.read(rendered / NO_BASH_EXTENSION_REL), encoding="utf-8")
        base = self.session_tools(project, "base")
        tools = self.session_tools(
            project, "agent", observer_src=_READD_BASH_OBSERVER,
            messages=("/mdb-add-bash", "hello"), models=_UNREACHABLE_MODELS,
            extra_args=("--model", "fake/m"))
        self.assertNotIn("bash", base, "fixture precondition: session_start removed bash")
        self.assertEqual(tools, base, "§S2: the agent starts without the re-added bash")


class MemorySlicesMatchToolsTest(_ProjectCase):
    """\u00a7S8 "The memory slices" (finding b): with lean-ctx absent or unknown
    no stack memory template ``init`` scaffolds into ``docs/memory/`` names a
    lean-ctx tool \u2014 every stack family selected.

    MIGRATED (CR-MDB-060 §S1.1/§S3.1; was test_no_scaffolded_memory_slice_names_lean_ctx): the
    stack notes reach a project as its rendered stack skills' ``references/orchestration.md``, and
    ``init`` writes no ``docs/memory/``; the rule is held over those references."""

    def test_no_rendered_orchestration_reference_names_lean_ctx(self):
        for verdict in ("absent", "unknown"):
            with self.subTest(lean_ctx=verdict):
                self.write_install(self.verdicts(lean_ctx=verdict))
                target = self.root / f"proj-{verdict}"
                self.init_ok(target, stacks=",".join(scaffold.KNOWN_STACKS))
                self.assertFalse((target / "docs" / "memory").exists(),
                                 "CR-MDB-060 §S3.1: init writes no docs/memory/")
                slices = sorted((target / ".agents" / "skills").glob("*/references/orchestration.md"))
                self.assertEqual([p.parent.parent.name for p in slices],
                                 ["arduino-stack", "java-stack", "rust-stack"])
                found = {p.parent.parent.name: [ln for ln in p.read_text(encoding="utf-8").splitlines()
                                                if _LEAN_CTX_NAME_RE.search(ln)] for p in slices}
                self.assertEqual({k: v for k, v in found.items() if v}, {})


class AgentRenderFailureRefusedTest(_ProjectCase):
    """\u00a7S8 "Validated before the first write" (finding F1): ``init`` and
    ``modelb-axi agents`` render every agent in memory during validation; a
    render failure \u2014 a missing or unreadable built-in passages file, or a
    definition still naming lean-ctx \u2014 exits 2 with an error envelope and
    writes nothing, ``--dry-run`` included. The assets are a private copy of
    ``generator/`` at the fixture's configured asset root."""

    def setUp(self):
        super().setUp()
        # _install_toml_text's asset_root is <modelb_home>/no-asset-root-here.
        self.assets = self.modelb_home / "no-asset-root-here"
        shutil.copytree(GENERATOR_DIR, self.assets / "generator",
                        ignore=shutil.ignore_patterns("agents", "__pycache__"))
        self.passages = self.assets / "generator" / "templates" / agents.BUILTIN_PASSAGES_NAME

    def _break(self, how: str) -> None:
        if how == "missing":
            self.passages.unlink()
        elif how == "unreadable":
            self.passages.write_text("[[passage]\nlean = ", encoding="utf-8")
        else:  # a definition still naming lean-ctx: no passages at all
            self.passages.write_text("# no passages\n", encoding="utf-8")

    def _restore(self) -> None:
        shutil.copy2(GENERATOR_DIR / "templates" / agents.BUILTIN_PASSAGES_NAME, self.passages)

    def assert_refused(self, rc: int, axi: dict, err: str) -> None:
        self.assertEqual((rc, axi.get("ok")), (2, False), f"stderr={err!r}")
        self.assertTrue(axi.get("warnings"), f"the error envelope names the failure; {axi!r}")

    def test_init_refuses_a_render_failure_before_writing_dry_run_included(self):
        for how in ("missing", "unreadable", "leftover"):
            for dry_run in (False, True):
                with self.subTest(failure=how, dry_run=dry_run):
                    self._restore()
                    self._break(how)
                    self.write_install(self.verdicts(lean_ctx="absent"))
                    target = self.root / f"proj-{how}-{dry_run}"
                    self.assert_refused(*self.run_init(target, dry_run=dry_run))
                    self.assertFalse(target.exists(), "nothing is written")

    def test_present_lean_ctx_does_not_need_the_passages_file(self):
        self._break("missing")
        self.write_install(self.verdicts())
        target = self.root / "proj"
        self.init_ok(target)
        self.assertTrue((target / PI_AGENTS_RELDIR / _agent_name(STACK, "red")).is_file())

    def _run_agents(self, target: Path) -> tuple[int, dict, str]:
        args = argparse.Namespace(stacks=None, force_managed=False)
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.dict(os.environ, {"HOME": str(self.home),
                                         AGENT_DIR_ENV: str(self.agent_dir)}),
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err),
        ):
            rc = scaffold.run_agents(args, self.modelb_home, project_root=target)
        return rc, decode_axi(out.getvalue()), err.getvalue()

    def test_the_agents_verb_refuses_a_render_failure_and_writes_nothing(self):
        self.write_install(self.verdicts())
        target = self.root / "proj"
        self.init_ok(target)
        before = {p: p.read_bytes() for p in target.rglob("*")
                  if p.is_file() and ".git" not in p.parts}
        self.write_install(self.verdicts(lean_ctx="absent"))
        for how in ("missing", "unreadable", "leftover"):
            with self.subTest(failure=how):
                self._restore()
                self._break(how)
                self.assert_refused(*self._run_agents(target))
                after = {p: p.read_bytes() for p in target.rglob("*")
                         if p.is_file() and ".git" not in p.parts}
                self.assertEqual(after, before, "nothing is written")


#: CR-MDB-088 §S2's bullets, as its spec words them, for the category ``kb-cat``: the
#: detector's good case. MIGRATED at CR-MDB-088 (§S2): both restore forms select their store
#: with ``store=facts`` (amended at cycle 295's VERIFY); they named ``category=facts``.
# MIGRATED at CR-MDB-090 (§S5): gains §S5's bullet after the cached-reads bullet — AXI commands
# through `ctx_shell` with `raw=true`, the truncated run's full-output file, and the machine-wide
# context ledger.
# MIGRATED at CR-MDB-091 (§S4): gains the project-config note as its last bullet
# (:data:`GOOD_PROJECT_CONFIG_NOTE`), so the bullet indices above it are unchanged.
# MIGRATED at CR-MDB-092 (§S7.2, §S8.4): gains the reach bullet third, after the CR-MDB-090
# tool-form bullet, with `since=<base>`; every bullet after it moves down one.

#: CR-MDB-091 §S4 — the note bullet, in the spec's words: the root's ``.lean-ctx.toml`` sets the
#: fact cap and turns automatic consolidation off, needs no ``lean-ctx trust`` and is re-rendered by
#: ``modelb-axi agents``; a hand-added sensitive key applies only after ``lean-ctx trust``, which is
#: lean-ctx's decision and not Pi's ``/trust``; a hand-edited file is left alone unless
#: ``--force-managed``. It names "the knowledge store", never the ``lean-ctx knowledge`` CLI.
#: ``tests.test_lean_ctx_project_config`` proves its detector on it.
GOOD_PROJECT_CONFIG_NOTE = """\
- The repository root's `.lean-ctx.toml` sets the knowledge store's fact cap and turns
  automatic consolidation off. It needs no `lean-ctx trust`, and it is Model B's:
  `modelb-axi agents` re-renders it. A security-sensitive key added to it by hand applies only
  after `lean-ctx trust`, which is lean-ctx's own decision and not Pi's `/trust`. A hand-edited
  file is left alone by `modelb-axi agents` unless `--force-managed`, which replaces it and
  drops the added keys.
"""

GOOD_POINTER = """\
## lean-ctx (for the orchestrator working this project)
- Prefer lean-ctx's cached reads and compressed shell over the harness's built-in read and
  shell tools.
- Run AXI commands through `ctx_shell` with `raw=true`. When Pi truncates a run, read the
  envelope whole from the full-output file its notice names. lean-ctx's context ledger is
  machine-wide: ignore its evict hints, and never evict or reset it.
- **Reach tools** for gap analysis, the spec pre-review and close-out: `ctx_graph`
  (`action=impact`; `action=diff`, `since=<base>`), `ctx_callgraph` (`action=callers`),
  `ctx_explore` and `ctx_compose`. lean-ctx serves `ctx_graph` and `ctx_explore` only under its
  `standard` or `power` tool profile (or a `tools_enabled` list naming them). A sub-agent has
  only the tools its definition's `tools:` lists; a dispatch type with none (`general-purpose`)
  gets Pi's built-ins and no `ctx_*` tool.
- Keep this project's execution knowledge in lean-ctx's knowledge store under the category
  `kb-cat` (`KNOWLEDGE_CATEGORY` in `.env`), through the session's `ctx_knowledge` tool. Never
  use the `lean-ctx knowledge` CLI: its project does not follow the working directory.
- **Restore.** At bootstrap, Mainline or Solo restores the category's archived facts with
  `ctx_knowledge` `action=restore`, `store=facts` and
  `query=kb-cat`, and repeats it until it restores nothing (each restore returns at most 50
  items). The query is a substring match on each archived fact's category, key and value,
  through an archive shared between projects, so a scoped restore can still bring in another
  project's facts under the same or a containing name; such a fact is removed at
  reconciliation and reported. Never restore unscoped. A Track never restores.
- **List.** List the category with `action=recall`, `category=kb-cat` and `limit=200`.
  While the answer ends with `→ more: … offset=<n>`, list again with that `offset`. The
  category is kept to 10 facts. When the answer shows fewer facts than its total and has no
  `→ more` line, report it to the user: on lean-ctx older than 3.12.5, with the remediation
  `lean-ctx update` and then a session restart; otherwise, as facts the store withheld.
  A Track only lists.
- **Rewrite first.** The restored facts are those the listing shows below 30% confidence.
  Decide each fact's outcome first; then, before any other write, rewrite each restored fact
  that is kept with `action=remember` under its key; only then make the reconciliation's
  removals and other rewrites. A rewrite that changes a fact's text must answer `Updated`. An
  answer `Confirmed` may have kept the old text: remove the fact with `action=remove`, then
  remember it again with `action=remember`, which must answer `Remembered`. Report any other
  answer to the user. Re-confirming a restored fact rewrites the same text, so its answer is
  `Confirmed`. A fact a rewrite archives again is restored by its key, with `action=restore`,
  `store=facts` and `query="kb-cat <key>"`, and rewritten at once. Every `remember` and `remove` archives each fact still below the store's
  0.3 archive threshold, and `action=feedback` does not lift a fact over that threshold.
""" + GOOD_PROJECT_CONFIG_NOTE


class LeanCtxPointerDetectorTest(unittest.TestCase):
    """CR-MDB-088 §S2: :func:`pointer_findings`, proved both ways on synthetic text."""

    #: finding -> (text in GOOD_POINTER, its replacement): each mutation loses one thing.
    MUTATIONS = {
        "ctx_knowledge": ("ctx_knowledge", "knowledge tool"),
        "scoped restore repeated until it restores nothing": (
            "and repeats it until it restores nothing", "once"),
        "substring scope and another project's facts removed": (
            "such a fact is removed at\n  reconciliation and reported", "such a fact is kept"),
        "restore by key": ('`query="kb-cat <key>"`', "`query=kb-cat`"),
        # MIGRATED at CR-MDB-107 (§S2.1): the anchor follows the listing's three arguments.
        "listing with action=recall": ("`action=recall`, `category=kb-cat`",
                                       "`action=recall`, `query=kb-cat`"),
        # MIGRATED at CR-MDB-107 (§S2.1): the "showing" and "export, and reading its file prompts
        # the user" mutations go with their findings; the List bullet's and the Rewrite-first
        # bullet's findings (§S2, §S4.3) are each lost by their one mutation.
        LIST_LIMIT: (", `category=kb-cat` and `limit=200`", " and `category=kb-cat`"),
        LIST_PAGED: ("While the answer ends with `→ more: … offset=<n>`, list again with that "
                     "`offset`. ", ""),
        LIST_BOUND: ("kept to 10 facts", "kept small"),
        LIST_SHORT: ("`lean-ctx update` and then a session restart", "an upgrade"),
        LIST_NO_EXPORT: ("withheld.\n  A Track only lists.",
                         "withheld; `action=export` writes the rest to a file.\n  A Track only "
                         "lists."),
        REWRITE_UPDATED: ("must answer `Updated`", "is written"),
        REWRITE_CONFIRMED: ("which must answer `Remembered`", "which writes it"),
        REWRITE_OTHER: (" Report any other\n  answer to the user.", ""),
        REWRITE_RECONFIRM: ("so its answer is\n  `Confirmed`", "so its answer is\n  `Updated`"),
        REWRITE_NO_EXPORT: ("those the listing shows below 30%",
                            "those the listing (or the export) shows below 30%"),
        "action=remember": ("with `action=remember` under its key", "under its key"),
        "restored facts are those below 30% confidence": ("below 30%", "below half"),
        "feedback does not lift a fact over the threshold": (
            "`action=feedback` does not lift a fact over that threshold",
            "`action=feedback` re-confirms it"),
        "order: the kept restored facts rewritten before the other writes": (
            # MIGRATED at CR-MDB-107 (§S2.2): the anchor follows the bullet's new line breaks.
            "then, before any other write, rewrite each restored fact\n  that is kept with "
            "`action=remember` under its key; only then make the reconciliation's\n  removals and "
            "other rewrites.",
            "then make the reconciliation's removals and other rewrites; only then, before any "
            "other write, rewrite each restored fact that is kept with `action=remember`."),
        "a Track never restores": ("A Track never restores.", ""),
        "a Track only lists": ("A Track only lists.", ""),
        "the CLI named other than to forbid it": (
            "Never\n  use the `lean-ctx knowledge` CLI", "Use\n  the `lean-ctx knowledge` CLI"),
        # MIGRATED at CR-MDB-090 (§S5): the two new findings, each lost by its one mutation.
        "AXI commands run through ctx_shell with raw=true": (
            "through `ctx_shell` with `raw=true`", "through `ctx_shell`"),
        "the context ledger is machine-wide: never evicted or reset": (
            "and never evict or reset it", "and evict or reset it when it fills"),
        # MIGRATED at CR-MDB-103 (§S4.2): the reach finding's mutation (CR-MDB-092 §S7.2, §S8.4)
        # removed with the finding.
    }

    def test_the_good_pointer_has_no_finding(self):
        self.assertEqual(pointer_findings(GOOD_POINTER, "kb-cat"), [])

    def test_each_mutation_is_found(self):
        for finding, (old, new) in self.MUTATIONS.items():
            with self.subTest(finding=finding):
                # `ctx_knowledge` is named twice (bullets 2 and 3): every naming goes.
                expected = 2 if old == "ctx_knowledge" else 1
                self.assertEqual(GOOD_POINTER.count(old), expected, f"mutation anchor {old!r}")
                self.assertIn(finding, pointer_findings(GOOD_POINTER.replace(old, new), "kb-cat"))

    def test_the_listing_before_the_restore_is_found(self):
        # MIGRATED at CR-MDB-090 (§S5): §S5's bullet is the second, so the restore and the
        # listing are bullets 4 and 5 (were 3 and 4).
        # MIGRATED at CR-MDB-092 (§S7.2): the reach bullet is the third, so the restore and the
        # listing are bullets 5 and 6 (were 4 and 5).
        bullets = GOOD_POINTER.split("\n- ")
        self.assertTrue(bullets[5].startswith("**Restore.**"), bullets[5])
        self.assertTrue(bullets[6].startswith("**List.**"), bullets[6])
        swapped = "\n- ".join(bullets[:5] + [bullets[6], bullets[5]] + bullets[7:])
        self.assertEqual(pointer_findings(swapped, "kb-cat"),
                         ["order: restore before the listing"])

    def test_the_truncated_run_sentence_is_part_of_the_raw_finding(self):
        """CR-MDB-090 §S5: the bullet also reads a truncated run whole from Pi's full-output
        file; without that sentence the raw finding stands, and nothing else."""
        sentence = (" When Pi truncates a run, read the\n  envelope whole from the full-output file its "
                    "notice names.")
        self.assertEqual(GOOD_POINTER.count(sentence), 1)
        self.assertEqual(pointer_findings(GOOD_POINTER.replace(sentence, ""), "kb-cat"),
                         ["AXI commands run through ctx_shell with raw=true"])

    def test_the_ledger_rule_in_another_bullet_than_its_machine_wide_does_not_count(self):
        """CR-MDB-090 §S5: the ledger rule is one bullet — split it and the finding stands."""
        old = "lean-ctx's context ledger is\n  machine-wide: ignore its evict hints"
        self.assertEqual(GOOD_POINTER.count(old), 1)
        split = GOOD_POINTER.replace(old, "lean-ctx's context ledger is\n  machine-wide.\n- Ignore "
                                          "its evict hints")
        self.assertEqual(pointer_findings(split, "kb-cat"),
                         ["the context ledger is machine-wide: never evicted or reset"])

    def test_todays_section_without_the_tool_form_bullet_lacks_exactly_the_two_new_findings(self):
        """CR-MDB-090 §S5: the section as ``init`` renders it today (no tool-form bullet)."""
        bullet = ("- Run AXI commands through `ctx_shell` with `raw=true`. When Pi truncates a run, "
                  "read the\n  envelope whole from the full-output file its notice names. "
                  "lean-ctx's context ledger is\n  machine-wide: ignore its evict hints, and never "
                  "evict or reset it.\n")
        self.assertEqual(GOOD_POINTER.count(bullet), 1)
        self.assertEqual(pointer_findings(GOOD_POINTER.replace(bullet, ""), "kb-cat"),
                         ["AXI commands run through ctx_shell with raw=true",
                          "the context ledger is machine-wide: never evicted or reset"])

    def test_todays_pointer_wording_is_found_wanting(self):
        today = ("## lean-ctx (x)\n- At bootstrap, load that category, and only that category: "
                 "restore its archived facts, then list it.\n")
        self.assertIn("scoped restore repeated until it restores nothing",
                      pointer_findings(today, "kb-cat"))

    def test_a_restore_naming_category_facts_instead_of_store_facts_is_found(self):
        """CR-MDB-088 §S2 (amended at cycle 295's VERIFY): lean-ctx's restore reads ``store``
        and ignores ``category``, so each restore form naming ``category=facts`` is a finding."""
        named = "category=facts named (a restore selects its store with store=facts)"
        self.assertEqual(GOOD_POINTER.count("`store=facts`"), 2)
        # The scoped restore names `category=facts`. MIGRATED at CR-MDB-092 (§S7.2): the
        # comment named its bullet number, which the reach bullet moves.
        scoped = GOOD_POINTER.replace("`store=facts`", "`category=facts`", 1)
        found = pointer_findings(scoped, "kb-cat")
        self.assertIn("scoped restore repeated until it restores nothing", found)
        self.assertIn(named, found)
        self.assertNotIn("restore by key", found)
        # The restore by key names `category=facts`.
        head, _, tail = GOOD_POINTER.rpartition("`store=facts`")
        found = pointer_findings(head + "`category=facts`" + tail, "kb-cat")
        self.assertIn("restore by key", found)
        self.assertIn(named, found)
        self.assertNotIn("scoped restore repeated until it restores nothing", found)
        # Both arguments named: the store is right, and `category=facts` is still a finding.
        both = GOOD_POINTER.replace("`store=facts`", "`store=facts`, `category=facts`")
        self.assertEqual(pointer_findings(both, "kb-cat"), [named])
        # A look-alike argument is not the store.
        lookalike = GOOD_POINTER.replace("`store=facts`", "`restore=facts`", 1)
        self.assertIn("scoped restore repeated until it restores nothing",
                      pointer_findings(lookalike, "kb-cat"))

    def test_each_part_of_the_short_listing_report_is_needed(self):
        """CR-MDB-107 §S2.1: the report, its remediation and the restart each count alone."""
        for old, new in (("report it to the user", "carry on"),
                         ("`lean-ctx update`", "an update"),
                         (" and then a session restart", ""),
                         ("has no\n  `→ more` line", "has a\n  `→ more` line")):
            with self.subTest(cut=old):
                self.assertEqual(GOOD_POINTER.count(old), 1, f"cut anchor {old!r}")
                self.assertEqual(pointer_findings(GOOD_POINTER.replace(old, new), "kb-cat"),
                                 [LIST_SHORT])

    def test_a_listing_that_never_lists_again_from_the_offset_is_found(self):
        """CR-MDB-107 §S2.1: naming the ``→ more`` line is not enough; the listing is made
        again from its ``offset``."""
        old = "list again with that `offset`"
        self.assertEqual(GOOD_POINTER.count(old), 1)
        self.assertEqual(pointer_findings(GOOD_POINTER.replace(old, "stop"), "kb-cat"),
                         [LIST_PAGED])

    def test_the_list_checks_hold_only_in_the_bullet_that_lists_the_category(self):
        """CR-MDB-107 §S2.1: ``limit=200`` in another bullet than the listing is a finding."""
        moved = GOOD_POINTER.replace(", `category=kb-cat` and `limit=200`",
                                     " and `category=kb-cat`").replace(
            "- **Restore.**", "- Pass `limit=200`.\n- **Restore.**")
        self.assertEqual(pointer_findings(moved, "kb-cat"), [LIST_LIMIT])

    def test_an_unscoped_rewrite_check_is_found(self):
        """CR-MDB-107 §S4.3: without the rewrite that changes a fact's text, the answers it
        checks have no scope."""
        old = "A rewrite that changes a fact's text must answer `Updated`."
        self.assertEqual(GOOD_POINTER.count(old), 1)
        self.assertEqual(pointer_findings(GOOD_POINTER.replace(old, ""), "kb-cat"),
                         [REWRITE_UPDATED, REWRITE_CONFIRMED, REWRITE_OTHER])

    def test_remove_after_remember_is_not_the_confirmed_check(self):
        """CR-MDB-107 §S4.3: on ``Confirmed`` the fact is removed, then remembered."""
        old = ("remove the fact with `action=remove`, then\n  remember it again with "
               "`action=remember`")
        self.assertEqual(GOOD_POINTER.count(old), 1)
        swapped = GOOD_POINTER.replace(old, "remember it again with `action=remember`, then\n  "
                                            "remove the old one with `action=remove`")
        self.assertEqual(pointer_findings(swapped, "kb-cat"), [REWRITE_CONFIRMED])

    def test_another_categorys_query_is_not_this_ones(self):
        other = GOOD_POINTER.replace("`query=kb-cat`", "`query=kb-cat-old`")
        self.assertIn("scoped restore repeated until it restores nothing",
                      pointer_findings(other, "kb-cat"))

    # MIGRATED at CR-MDB-103 (§S4.2): REACH_CUTS and the reach finding's three proofs
    # (test_each_reach_cut_is_found_and_nothing_else,
    # test_the_reach_bullet_split_across_two_bullets_is_found,
    # test_todays_section_without_the_reach_bullet_lacks_exactly_the_reach_finding; CR-MDB-092
    # §S7.2, §S8.4) are removed with the finding. GOOD_POINTER keeps its reach bullet: a synthetic
    # fixture whose bullet positions the other proofs index.


class ContractCheckersTest(unittest.TestCase):
    """The checkers above, proved on synthetic input so they can fail."""

    CONTRACT = (
        "# P\n\n## Harness capability contract (x)\nintro\n"
        "- `dispatch` (required): absent — `pi install npm:x`\n"
        "- `uv`: present\n"
        "- `sandesh`: unknown — `uv tool install sandesh-relay`\n"
        "\n## lean-ctx (orchestrator)\n- keep facts under `k-workflow`\n"
        "\n## Generator note\n- n\n"
    )

    def test_contract_section_and_subject_lines(self):
        section = _contract(self.CONTRACT)
        self.assertNotIn("Generator note", section)
        self.assertNotIn("k-workflow", section)
        self.assertEqual(len(_subject_lines(section, "uv")), 1,
                         "the sandesh line mentions uv but is not uv's line")
        self.assertEqual(_STATE_RE.findall(_subject_lines(section, "sandesh")[0]), ["unknown"])
        self.assertEqual(_subject_lines(section, "gh"), [])

    def test_lean_ctx_sections(self):
        self.assertEqual(len(_lean_ctx_sections(self.CONTRACT)), 1)
        self.assertEqual(_lean_ctx_sections("# P\n## Harness capability contract\n"
                                            "- `lean-ctx`: present\n"), [])

    def test_agent_checkers(self):
        text = ("---\nname: a\ntools: read, bash, grep\npermission:\n  read: allow\n"
                "  bash: allow\n  write: deny\n---\n\n## Tool Usage (built-ins)\n"
                "Use `read`, `grep` and `bash`.\n")
        self.assertEqual(_tools(text), ["read", "bash", "grep"])
        self.assertEqual(_allowed(text), ["read", "bash"])
        self.assertEqual(_lean_ctx_mentions(text), [])
        self.assertEqual(_lean_ctx_mentions(text + "Run via `ctx_shell`.\n"),
                         ["Run via `ctx_shell`."])
        self.assertEqual(_lean_ctx_mentions("Prefer lean-ctx.\n"), ["Prefer lean-ctx."])
        self.assertEqual(len(_tool_usage_sections(text)), 1)


if __name__ == "__main__":
    unittest.main()
