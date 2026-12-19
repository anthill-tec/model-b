"""The pre-merge gate measures coverage of the package and every script — the config, the check
tool and the map's text.

Contract: ``docs/changes/CR-MDB-073-coverage-for-the-package-and-scripts.md`` (design record:
PRD D5's 2026-10-17 ruling). This module holds §S1, §S2, §S5 and §S8.

Class map:

- ``CoverageConfigTest`` — §S1: ``pyproject.toml`` parses, its ``[tool.coverage.run]`` is exactly
  §S1's ``source`` (in order) and ``patch``, its ``[tool.coverage.report]`` exactly §S1's ``omit``.
- ``CoverageCheckTableTest``, ``CoverageCheckMissingFilesTest``, ``CoverageCheckVerdictTest``,
  ``CoverageCheckErrorTest``, ``CoverageCheckBaselineErrorTest``, ``CoverageCheckWritesNothingTest``
  — §S2: ``tools/coverage-check.py`` driven as a subprocess, exactly as documented, from a temp
  project root holding a synthetic ``pyproject.toml``, lcov and baseline. The baseline is the
  previous gate's coverage, read from the board (user ruling 2026-12-19): a saved
  ``python-crucible.py run <event> --files all`` output (:func:`_saved_run`), whose last ``axi:``
  envelope's ``coverage.files`` rows the tool sums. ``--baseline`` is required. Nothing here runs
  coverage or the suite.
- ``CoverageCheckStdlibTest`` — §S2: the tool imports only the standard library and Model B's own
  stdlib-only ``modelb_axi`` (its TOON decoder), and its first line is ``#!/usr/bin/env python3``.
- ``AgentsMdMapDetectorTest`` / ``AgentsMdMapTest`` — §S5: the ``tools/`` row, the check tool in
  Development Commands, the two coverage tables in Important Files, and the force-include sentence
  unchanged.
- ``PythonReferenceDeltasDetectorTest`` / ``PythonReferenceDeltasTest`` — REVERSED at CR-MDB-108
  §S8 (CR-CRU-192; user 2026-11-30): CR-MDB-073 §S4's three "Model B deltas" described the 0.4.0
  client's coverage procedure, which the 0.5.0 client replaces (its default source is the
  project's coverage config, it erases stale data itself, and subprocess coverage needs
  coverage.py 7.14). ``skills-src/crucible/references/python.md`` now carries none of them
  (:data:`DELTA_CHECKS`): no ``--cov-source`` anywhere in it, no coverage.py 7.10 floor, and no
  hand-erase of ``.coverage`` and ``.coverage.*`` before a coverage run. Proved on synthetic text
  first, each retired delta alone; the conforming sample also passes the skill guards (raw runner,
  AXI envelope, client-path anchoring, registry key, manual run), so the contract is satisfiable.
  The new statement itself is prose, reviewed, not tested (CR-MDB-108 AC7; PRD D6).
- RETIRED at CR-MDB-108 §S7 (user 2026-11-30): ``CrucibleReportPythonUnchangedTest`` (CR-MDB-073
  §S4: ``skills-src/crucible-report-python/`` byte-identical to its committed state on the
  merge-base with develop, and the ``crucible`` skill's frontmatter unchanged) and its drift
  reader's ``TreeDriftDetectorTest``. The bundle is no longer a byte-faithful import: it is Model
  B's, synced to each Crucible release by that release's doc-sync, and CR-MDB-108 rewrites it for
  the 0.5.0 client, so "unchanged against develop" no longer holds by design. (The skills loading in
  Pi with no diagnostics stays the Pi skill-loader gate in ``tests/test_skill_shape.py``.)

DELETED by the 2026-12-19 chore (user ruling 2026-12-19: ``AGENTS.md`` records no test count and
no coverage figure — coverage is read from the board — and its prose is reviewed, not tested):
``CovSourceDetectorTest`` / ``AgentsMdCovSourceTest`` (§S1: the coverage commands ``AGENTS.md``
shows), ``GateStepsDetectorTest`` / ``AgentsMdGateStepsTest`` (§S3: the gate's steps),
``AgentsMdCoverageBaselineTest`` (§S3: the ``Coverage baseline:`` line) and
``CloseOutBulletDetectorTest`` / ``AgentsMdCloseOutBulletTest`` (§S3: the close-out bullet), with
the helpers and synthetic text only they used.

The §S2 tests assert the observable contract only: a table line per area and one for the total
(the area or ``total``, ``<hit>/<found>`` and the one-decimal percent as whole tokens), the
expected files the lcov has no record for named on stdout and no other expected file, a line
naming ``scripts/gate-lock.sh`` as unmeasured, the exit code, and the facts on stderr (a
figure, a path, the envelope's own error), never their wording. Every tool
test first asserts the tool exists, because a missing script also makes ``python3`` exit 2.

Stdlib only.
"""

import ast
import copy
import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

from tests._helpers import (
    REPO_ROOT,
    _fenced_commands,
    axi_findings,
    manual_run_findings,
    md_section,
    norm_units,
    normalise,
    runner_findings,
    units,
)
from tests.test_project_registry_schema import _registry_names_named

# The client-path anchoring detector, from tests/test_client_path_anchoring.py (deleted 2026-12-19).
#: §S2 — the gated trees, exactly as the spec lists them.
#: MIGRATED at CR-MDB-068 C3 RED (§S8): ``workflows-src/`` ships (the rendered release
#: workflow's parts and scripts) and is gated with the other asset roots (was without it).
GATED_TREES = (
    "skills-src",
    "generator",
    "hooks-src",
    "contracts",
    "modelb_axi",
    "scripts",
    "workflows-src",
    "docs/research",
    "docs/install-guide.md",
    "README.md",
    "AGENTS.md",
    "tests",
)

#: §S2 — exempt path prefixes (dated records). CR-MDB-032 §S1 dropped ``tests/``: the gate scans
#: the suite too, so its detector fixtures build every forbidden spelling from split literals.
EXEMPT_PREFIXES = ("archive/", "audits/", "docs/changes/")

#: §S2 — the one exempt LINE: the handover's provenance line (file, line prefix).
PROVENANCE_EXEMPTION = ("skills-src/CRUCIBLE-HANDOVER.md", "- **Origin repo:** ")

#: §S2 — the one exempt FILE: the verbatim secured record of Crucible's guard suite (a historical
#: artifact, not instructions) — orchestrator ruling on CR-MDB-020 C1 RED; the spec is amended.
EXEMPT_FILES = ("docs/research/crucible-clients-skills-guard.test.ts",)

#: Split literals (CR-MDB-032 §S1): with ``tests/`` gated, this module must not itself carry the
#: checkout, unrooted or mirror spellings its fixtures exercise, so it assembles them from parts.
_CHECKOUT = "data" + "_projects/crucible"

CLIENT_FILE_RE = r"(?:[a-z]+|<stack>|\{stack\}|\*)-crucible\.py"

RE_CHECKOUT = re.compile(re.escape(_CHECKOUT))

#: §S2 — every client file named under a directory; group 1 is the directory token (no whitespace,
#: quote, backtick, bracket or paren), so ``<crucible-clients>/…`` and ``crucible:clients/…`` are
#: read whole.
RE_CLIENT_IN_DIR = re.compile(r"([^\s`'\"()\[\]]*)/" + CLIENT_FILE_RE)

#: §S2 — the only directories a client may be named under: the anchor, and its ``$HOME`` spelling.
ANCHORED_CLIENT_DIRS = ("~/.crucible/clients", "$HOME/.crucible/clients", "${HOME}/.crucible/clients")

RE_MIRROR = re.compile(r"\.claude/scripts/[\w<>{}*./-]*-crucible\.py")

_SKIP_DIRS = {"__pycache__"}


def _iter_text_files(root, rel_root):
    """Yield (rel, text) for every UTF-8 file under ``root/rel_root`` (dir or file)."""
    target = root / rel_root
    if target.is_file():
        paths = [target]
    elif target.is_dir():
        paths = sorted(p for p in target.rglob("*") if p.is_file())
    else:
        return
    for path in paths:
        rel = path.relative_to(root).as_posix()
        parts = Path(rel).parts
        if any(p in _SKIP_DIRS or (p.startswith(".") and p != ".") for p in parts):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        yield rel, text


def _anchoring_hits(root, trees=GATED_TREES):
    """Return [(rel, lineno, kind, line)] — every unanchored client path in ``trees``.

    kinds: ``checkout`` (a personal Crucible checkout), ``unrooted`` (a client file named under a
    directory that is not one of ``ANCHORED_CLIENT_DIRS``), ``mirror`` (the retired
    ``~/.claude/scripts/…-crucible.py``, including sub-directories). A bare ``<stack>-crucible.py``
    with no directory names no location and is not a hit.
    """
    hits = []
    for tree in trees:
        for rel, text in _iter_text_files(root, tree):
            if rel.startswith(EXEMPT_PREFIXES) or rel in EXEMPT_FILES:
                continue
            for lineno, line in enumerate(text.splitlines(), 1):
                if rel == PROVENANCE_EXEMPTION[0] and line.startswith(PROVENANCE_EXEMPTION[1]):
                    continue
                if RE_CHECKOUT.search(line):
                    hits.append((rel, lineno, "checkout", line))
                for m in RE_CLIENT_IN_DIR.finditer(line):
                    directory = m.group(1).rsplit("=", 1)[-1].lstrip("*")
                    if directory in ANCHORED_CLIENT_DIRS or ".claude/scripts" in directory:
                        continue  # anchored, or the mirror (reported under its own kind)
                    hits.append((rel, lineno, "unrooted", line))
                    break
                if RE_MIRROR.search(line):
                    hits.append((rel, lineno, "mirror", line))
    return hits


def _fixture_tree(files):
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp, root

AGENTS_MD = REPO_ROOT / "AGENTS.md"
PYPROJECT = REPO_ROOT / "pyproject.toml"
TOOL = REPO_ROOT / "tools" / "coverage-check.py"

#: §S1 — ``[tool.coverage.run]`` and ``[tool.coverage.report]``, exactly.
SOURCE = ["modelb_axi", "scripts", "hooks-src/scripts", "workflows-src", "tools"]
PATCH = ["subprocess"]
OMIT = ["scripts/toon.py"]

#: The Important Files sentence §S5 keeps as it is.
FORCE_INCLUDE_SENTENCE = (
    "`force-include` maps `skills-src`, `generator`, `scripts`, `hooks-src`, `workflows-src` into "
    "`modelb_axi/_assets/` (`contracts/` is repo-only: no runtime consumer, not in the wheel or the "
    "sdist). **Any new asset root must be added there or it will not ship in the wheel.**")


# ------------------------------------------------------------------ helpers ----


def _commands(text: str) -> list[str]:
    """Every command ``text`` shows: its fenced commands (comments cut, continuations joined) and
    the code spans of its prose, each with its whitespace collapsed."""
    prose = re.sub(r"^[ \t]*```.*?^[ \t]*```[^\n]*$", " ", text, flags=re.S | re.M)
    spans = [" ".join(span.split()) for span in re.findall(r"`([^`]+)`", prose)]
    return _fenced_commands(text) + spans


def _flat(text: str) -> str:
    """``text`` with backticks dropped, whitespace collapsed and lower-cased — ``*`` kept, so a
    ``.coverage.*`` glob survives (``normalise`` drops it)."""
    return " ".join(text.replace("`", " ").split()).lower()


#: A removal of the coverage data: its file, its ``.coverage.*`` glob, and a removal verb — the §S8
#: deltas read the verb.
REMOVAL = (re.compile(r"test-reports/vidushi-mdb/\.coverage(?![\w.*])"),
           re.compile(r"\.coverage\.\*"),
           re.compile(r"(?<![\w-])(?:rm|remove[sd]?|delete[sd]?)(?![\w-])"))

# ----------------------------------------------------------------- §S5 checks ----

TOOLS_ROW = "the Key Directories table has a tools/ row: repo-only, never deployed"
DEV_COMMAND = "Development Commands show python3 tools/coverage-check.py <lcov>"
COVERAGE_TABLES = ("Important Files name pyproject.toml's [tool.coverage.run] and "
                   "[tool.coverage.report]")
FORCE_INCLUDE = "the force-include sentence is unchanged"


def map_findings(text: str) -> list[str]:
    """§S5: what ``AGENTS.md``'s map (``text``) lacks."""
    out = []
    rows = [normalise(line) for line in md_section(text, "## Key Directories").splitlines()
            if re.match(r"^\|\s*`?tools/?`?\s*\|", line.strip())]
    if not [r for r in rows if re.search(r"\brepo-only\b", r) and re.search(r"\bnever deployed\b", r)]:
        out.append(TOOLS_ROW)
    if not [c for c in _fenced_commands(md_section(text, "## Development Commands"))
            if re.match(r"^python3 tools/coverage-check\.py \S+", c)]:
        out.append(DEV_COMMAND)
    important = md_section(text, "## Important Files")
    if not [u for u in norm_units(important) if "pyproject.toml" in u
            and "[tool.coverage.run]" in u and "[tool.coverage.report]" in u]:
        out.append(COVERAGE_TABLES)
    if FORCE_INCLUDE_SENTENCE not in important:
        out.append(FORCE_INCLUDE)
    return out


# ------------------------------------------------------- synthetic AGENTS.md ----

GOOD_KEY_DIRS = (
    "## Key Directories\n\n| Path | Purpose |\n|---|---|\n"
    "| `scripts/` | The tool-script asset class, deployed to `~/.agents/scripts/` |\n"
    "| `tools/` | Repo-only tools, never deployed: `coverage-check.py`, the gate's coverage check |\n\n")
GOOD_DEV = (
    "## Development Commands\n\n```bash\n"
    "python3 generator/build.py --check\n"
    "python3 tools/coverage-check.py test-reports/vidushi-mdb/coverage.lcov   # the coverage check\n"
    "```\n\n")
GOOD_IMPORTANT = (
    "## Important Files\n\n"
    "- `pyproject.toml` — hatchling; " + FORCE_INCLUDE_SENTENCE + "\n"
    "- `pyproject.toml`'s `[tool.coverage.run]` (`source`, `patch`) and `[tool.coverage.report]` "
    "(`omit`) — the config every coverage run measures under.\n\n")
GOOD_AGENTS = "# Repository Guidelines\n\n" + GOOD_KEY_DIRS + GOOD_DEV + GOOD_IMPORTANT


# ------------------------------------------------------------------- §S1 ----


def _names_tools(entry: str) -> bool:
    return entry.rstrip("/") == "tools" or entry.startswith("tools/")


def tools_shipping_faults(config: dict) -> list[str]:
    """CR-MDB-052 §S1 item 11 (CR-MDB-073 VERIFY): ``tools/`` is repo-only — no entry of the
    wheel's ``packages`` or ``force-include`` and no entry of the sdist's ``only-include`` names
    it (empty = it ships in neither)."""
    targets = config.get("tool", {}).get("hatch", {}).get("build", {}).get("targets", {})
    wheel = targets.get("wheel", {})
    sdist = targets.get("sdist", {})
    places = (("the wheel's packages", wheel.get("packages", [])),
              ("the wheel's force-include", list(wheel.get("force-include", {}))),
              ("the sdist's only-include", sdist.get("only-include", [])))
    return [f"{place} names {entry!r}" for place, entries in places for entry in entries
            if _names_tools(entry)]


class ToolsShippingDetectorTest(unittest.TestCase):
    """CR-MDB-052 §S1 item 11 — :func:`tools_shipping_faults`, both ways on synthetic config."""

    CONFORMING = {"tool": {"hatch": {"build": {"targets": {
        "wheel": {"packages": ["modelb_axi"], "force-include": {"scripts": "modelb_axi/_assets/scripts"}},
        "sdist": {"only-include": ["modelb_axi", "scripts", "tools-guide.md"]},
    }}}}}

    def _with(self, target: str, key: str, value) -> dict:
        config = copy.deepcopy(self.CONFORMING)
        config["tool"]["hatch"]["build"]["targets"][target][key] = value
        return config

    def test_a_config_shipping_no_tools_passes(self):
        self.assertEqual(tools_shipping_faults(self.CONFORMING), [])

    def test_tools_in_the_sdist_only_include_bites(self):
        config = self._with("sdist", "only-include", ["modelb_axi", "tools"])
        self.assertEqual(tools_shipping_faults(config), ["the sdist's only-include names 'tools'"])

    def test_a_file_under_tools_in_the_sdist_only_include_bites(self):
        config = self._with("sdist", "only-include", ["tools/coverage-check.py"])
        self.assertEqual(tools_shipping_faults(config),
                         ["the sdist's only-include names 'tools/coverage-check.py'"])

    def test_tools_in_the_wheel_force_include_bites(self):
        config = self._with("wheel", "force-include", {"tools/": "modelb_axi/_assets/tools"})
        self.assertEqual(tools_shipping_faults(config),
                         ["the wheel's force-include names 'tools/'"])

    def test_tools_in_the_wheel_packages_bites(self):
        config = self._with("wheel", "packages", ["modelb_axi", "tools"])
        self.assertEqual(tools_shipping_faults(config), ["the wheel's packages names 'tools'"])


class CoverageConfigTest(unittest.TestCase):
    """§S1 — ``pyproject.toml``'s two coverage tables, exactly."""

    @classmethod
    def setUpClass(cls):
        with PYPROJECT.open("rb") as fh:
            cls.config = tomllib.load(fh)
        cls.coverage = cls.config.get("tool", {}).get("coverage", {})

    def test_coverage_run_is_exactly_the_source_list_in_order_and_the_subprocess_patch(self):
        self.assertEqual(self.coverage.get("run"), {"source": SOURCE, "patch": PATCH},
                         "§S1: [tool.coverage.run] is exactly source (in order) and patch")

    def test_coverage_report_omits_exactly_the_generated_toon_twin(self):
        self.assertEqual(self.coverage.get("report"), {"omit": OMIT},
                         "§S1: [tool.coverage.report] is exactly omit = [\"scripts/toon.py\"]")

    def test_the_wheel_force_include_is_untouched_by_the_coverage_tables(self):
        roots = list(self.config["tool"]["hatch"]["build"]["targets"]["wheel"]["force-include"])
        self.assertEqual(roots, ["skills-src", "generator", "scripts", "hooks-src", "workflows-src"],
                         "§S1/§S2: tools/ is repo-only and never ships in the wheel")

    def test_tools_is_outside_both_the_wheel_and_the_sdist_only_include(self):
        self.assertEqual(tools_shipping_faults(self.config), [],
                         "CR-MDB-052 §S1 item 11: tools/ is repo-only, in neither artifact")


# ------------------------------------------------------------------- §S2 ----


def _toml_list(items) -> str:
    return "[" + ", ".join(f'"{item}"' for item in items) + "]"


def _pyproject(source=SOURCE, omit=OMIT) -> str:
    return ("[project]\nname = \"fixture\"\nversion = \"0.0.0\"\n\n"
            f"[tool.coverage.run]\nsource = {_toml_list(source)}\npatch = [\"subprocess\"]\n\n"
            f"[tool.coverage.report]\nomit = {_toml_list(omit)}\n")


def _record(path: str, hit: int, found: int) -> str:
    """One lcov record as coverage.py 7.16 writes it: ``SF``, the ``DA`` lines, ``LF``/``LH``, a
    function block, ``end_of_record``."""
    lines = "".join(f"DA:{n},{1 if n <= hit else 0}\n" for n in range(1, found + 1))
    return (f"SF:{path}\n{lines}LF:{found}\nLH:{hit}\n"
            f"FN:1,{found},main\nFNDA:{1 if hit else 0},main\nFNF:1\nFNH:{1 if hit else 0}\n"
            "end_of_record\n")


def _lcov(records) -> str:
    return "".join(_record(*r) for r in records)


#: The fixture tree: every file the temp project root holds besides the config and lcov.
TREE = (
    "modelb_axi/__init__.py", "modelb_axi/cli.py", "modelb_axi/deploy.py", "modelb_axi/axi.py",
    "modelb_axi/sub/inner.py", "modelb_axi/__pycache__/cached.py",
    "scripts/worktree-flow.py", "scripts/schedule_db.py", "scripts/toon.py", "scripts/gate-lock.sh",
    "hooks-src/schema.md", "hooks-src/scripts/block-direct-python-test",
    "hooks-src/scripts/session-start-banner", "hooks-src/scripts/__pycache__/x.cpython-314.pyc",
    "workflows-src/stamp_version.py", "workflows-src/changelog_section.py",
    "workflows-src/release/test.yml",
    "tools/other.py",
    "docs/notes.md",
)
#: The known lcov: ``(path, hit, found)``; per area modelb_axi 12/16, scripts 1/4,
#: hooks-src/scripts 5/6, workflows-src 2/3, tools 0/7; total 20/36.
KNOWN = (
    ("modelb_axi/__init__.py", 1, 1),
    ("modelb_axi/cli.py", 8, 10),
    ("modelb_axi/deploy.py", 3, 5),
    ("scripts/worktree-flow.py", 1, 4),
    ("hooks-src/scripts/block-direct-python-test", 5, 6),
    ("workflows-src/stamp_version.py", 2, 3),
    ("tools/other.py", 0, 7),
)
KNOWN_AREAS = (("modelb_axi", 12, 16), ("scripts", 1, 4), ("hooks-src/scripts", 5, 6),
               ("workflows-src", 2, 3), ("tools", 0, 7))
KNOWN_TOTAL = (20, 36)
#: The expected files :data:`KNOWN` has no record for, under §S1's omit.
KNOWN_MISSING = ("modelb_axi/axi.py", "modelb_axi/sub/inner.py", "scripts/schedule_db.py",
                 "hooks-src/scripts/session-start-banner", "workflows-src/changelog_section.py")
#: Fixture files that are never expected: a ``report.omit`` path, a non-``*.py`` file under an
#: area, anything under ``__pycache__``, a file outside every area.
NEVER_EXPECTED = ("scripts/toon.py", "workflows-src/release/test.yml",
                  "modelb_axi/__pycache__/cached.py",
                  "hooks-src/scripts/__pycache__/x.cpython-314.pyc", "hooks-src/schema.md",
                  "docs/notes.md")


def _token(text: str) -> re.Pattern:
    """``text`` as a whole token: no path or word character on either side."""
    return re.compile(r"(?<![\w./-])" + re.escape(text) + r"(?![\w./-])")


def _figure(hit: int, found: int) -> re.Pattern:
    return re.compile(rf"(?<![\d/]){hit}/{found}(?![\d/])")


def _percent(hit: int, found: int) -> re.Pattern:
    return re.compile(r"(?<![\d.])" + re.escape(f"{100 * hit / found:.1f}") + r"(?![\d])")


def _table_lines(stdout: str, label: re.Pattern, hit: int, found: int) -> list[str]:
    """The stdout lines carrying ``label``, ``<hit>/<found>`` and the one-decimal percent."""
    return [line for line in stdout.splitlines()
            if label.search(line) and _figure(hit, found).search(line)
            and _percent(hit, found).search(line)]


def _snapshot(root: Path) -> dict:
    """Every path under ``root`` → its sha256 (``None`` for a directory)."""
    return {str(p.relative_to(root)): (hashlib.sha256(p.read_bytes()).hexdigest()
                                       if p.is_file() else None)
            for p in sorted(root.rglob("*"))}


#: The ``files`` table's columns, as ``python-crucible.py run <event> --files all`` prints them.
FILE_COLUMNS = ("file", "linesPercent", "linesCovered", "linesTotal", "functionsPercent",
                "functionsCovered", "functionsTotal")
#: The saved run's event id, as the board mints them.
EVENT = "evt-1797000000000-7"


def _cell(column: str, path: str, covered, total) -> str:
    """One cell of a ``files`` row; a ``None`` figure prints as the client prints it, ``null``."""
    percent = "null" if covered is None or not total else f"{100 * covered / total:g}"
    return {"file": path, "linesPercent": percent,
            "linesCovered": "null" if covered is None else str(covered),
            "linesTotal": "null" if total is None else str(total),
            "functionsPercent": "100", "functionsCovered": "1", "functionsTotal": "1"}[column]


def _coverage(rows, columns=FILE_COLUMNS, file_count=None, more_files=0) -> str:
    """The envelope's ``coverage`` block: ``rows`` of ``(path, covered, total)`` as its ``files``
    table, ``fileCount`` the number of rows unless given."""
    count = len(rows) if file_count is None else file_count
    head = (f"  coverage:\n    lines: 0\n    functions: 100\n    event: {EVENT}\n"
            f"    fileCount: {count}\n    moreFiles: {more_files}\n"
            f"    files[{len(rows)}]{{{','.join(columns)}}}:\n")
    return head + "".join("      " + ",".join(_cell(c, *row) for c in columns) + "\n"
                          for row in rows)


def _envelope(coverage: str, ok: str | None = "true", extra: str = "") -> str:
    """One ``run`` envelope as the client prints it; ``ok=None`` leaves the ``ok`` key out."""
    return ("axi:\n  verb: run\n" + ("" if ok is None else f"  ok: {ok}\n") + extra
            + "  tier: none\n  events: []\n"
            f"  run:\n    event: {EVENT}\n    kind: test\n    tier: regression\n"
            "    passed: 3\n    failed: 0\n    total: 3\n"
            "  failingTests: []\n" + coverage
            + "  help[1]: runs --cycle <id>\n  context:\n    projectKey: fixture-key\n"
            "  warnings: []\n")


def _saved_run(*envelopes: str) -> str:
    """A saved ``python-crucible.py run <event> --files all`` output: the client's notes, each
    envelope, and the client's one-line human summary after the last (which is not TOON)."""
    return (f"[crucible] fetching run {EVENT}\n" + "".join(envelopes)
            + f"run: ok=True {EVENT} test passed=3 failed=0\n")


def _split(hit: int, found: int) -> tuple:
    """``hit``/``found`` as two file rows, so only their SUM carries the figure."""
    return (("modelb_axi/cli.py", hit - hit // 2, found - found // 2),
            ("scripts/worktree-flow.py", hit // 2, found // 2))


class CoverageCheckFixture(unittest.TestCase):
    """A temp project root: :data:`TREE`, a ``pyproject.toml`` with §S1's tables, the known
    lcov at ``coverage.lcov`` and, at :attr:`BASELINE`, a saved run whose coverage sums to the
    known total. The tool runs exactly as documented — ``python3 tools/coverage-check.py <lcov>
    --baseline <saved run>`` — from the temp root."""

    BASELINE = "previous-gate.out"

    def setUp(self):
        self.assertTrue(TOOL.is_file(), "§S2: tools/coverage-check.py exists")
        self.root = Path(tempfile.mkdtemp(prefix="mdb-covcheck-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        for rel in TREE:
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("# fixture\n", encoding="utf-8")
        self.write("pyproject.toml", _pyproject())
        self.write("coverage.lcov", _lcov(KNOWN))
        self.baseline(*KNOWN_TOTAL)

    def write(self, rel: str, text: str) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def baseline(self, hit: int, found: int, rel: str = BASELINE) -> Path:
        """A saved run at ``rel`` whose two file rows sum to ``hit``/``found``."""
        return self.write(rel, _saved_run(_envelope(_coverage(_split(hit, found)))))

    def run_tool(self, *args: str, baseline: str | None = BASELINE) -> subprocess.CompletedProcess:
        """The tool on ``args``, with ``--baseline <baseline>`` unless ``baseline`` is None."""
        extra = [] if baseline is None else ["--baseline", baseline]
        proc = subprocess.run([sys.executable, str(TOOL), *args, *extra], cwd=self.root,
                              capture_output=True, text=True, timeout=60)
        self.assertNotIn("Traceback", proc.stderr, "the tool never fails with a traceback")
        return proc


class CoverageCheckTableTest(CoverageCheckFixture):
    """§S2 — the per-area table and the total, from the known lcov."""

    def test_each_area_has_exactly_one_line_with_its_hit_found_and_one_decimal_percent(self):
        proc = self.run_tool("coverage.lcov")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for area, hit, found in KNOWN_AREAS:
            with self.subTest(area=area):
                self.assertEqual(len(_table_lines(proc.stdout, _token(area), hit, found)), 1,
                                 f"§S2: one table line for {area}, {hit}/{found}; stdout:\n"
                                 f"{proc.stdout}")

    def test_the_extensionless_hook_record_counts_in_the_hooks_area_not_the_scripts_area(self):
        proc = self.run_tool("coverage.lcov")
        self.assertEqual(_table_lines(proc.stdout, _token("scripts"), 6, 10), [],
                         "§S2: hooks-src/scripts/<name> does not fold into scripts")
        self.assertEqual(len(_table_lines(proc.stdout, _token("hooks-src/scripts"), 5, 6)), 1,
                         proc.stdout)

    def test_the_total_line_carries_the_sum_and_its_one_decimal_percent(self):
        proc = self.run_tool("coverage.lcov")
        total = re.compile(r"\btotal\b", re.IGNORECASE)
        self.assertEqual(len(_table_lines(proc.stdout, total, *KNOWN_TOTAL)), 1,
                         f"§S2: one total line, 20/36 and 55.6; stdout:\n{proc.stdout}")

    def test_the_areas_come_from_the_projects_pyproject_source(self):
        self.write("pyproject.toml", _pyproject(source=["pkg", "bin"], omit=[]))
        self.write("pkg/a.py", "")
        self.write("bin/b.py", "")
        self.write("coverage.lcov", _lcov((("pkg/a.py", 2, 3), ("bin/b.py", 1, 7))))
        self.baseline(1, 10)
        proc = self.run_tool("coverage.lcov")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(len(_table_lines(proc.stdout, _token("pkg"), 2, 3)), 1, proc.stdout)
        self.assertEqual(len(_table_lines(proc.stdout, _token("bin"), 1, 7)), 1, proc.stdout)
        self.assertEqual([line for line in proc.stdout.splitlines()
                          if _token("modelb_axi").search(line)], [],
                         "§S2: an area the config does not declare has no line")


class CoverageCheckMissingFilesTest(CoverageCheckFixture):
    """§S2 — the expected files with no record, and ``scripts/gate-lock.sh`` as unmeasured."""

    def test_every_expected_file_without_a_record_is_named_and_no_other(self):
        proc = self.run_tool("coverage.lcov")
        for rel in KNOWN_MISSING:
            with self.subTest(missing=rel):
                self.assertRegex(proc.stdout, _token(rel), f"§S2: {rel} has no record")
        for rel, _hit, _found in KNOWN:
            with self.subTest(recorded=rel):
                self.assertNotRegex(proc.stdout, _token(rel), "a recorded file is not missing")

    def test_a_report_omit_path_a_yml_pycache_and_a_file_outside_the_areas_are_never_expected(self):
        proc = self.run_tool("coverage.lcov")
        for rel in NEVER_EXPECTED:
            with self.subTest(never=rel):
                self.assertNotRegex(proc.stdout, _token(rel), f"§S2: {rel} is not expected")

    def test_the_omit_comes_from_the_projects_report_table(self):
        self.write("pyproject.toml", _pyproject(omit=["modelb_axi/axi.py"]))
        proc = self.run_tool("coverage.lcov")
        self.assertNotRegex(proc.stdout, _token("modelb_axi/axi.py"), "now omitted")
        self.assertRegex(proc.stdout, _token("scripts/toon.py"),
                         "§S2: with no omit for it, scripts/toon.py is expected and missing")

    def test_scripts_gate_lock_sh_is_named_as_unmeasured(self):
        proc = self.run_tool("coverage.lcov")
        lines = [line for line in proc.stdout.splitlines()
                 if _token("scripts/gate-lock.sh").search(line)
                 and re.search(r"\bunmeasured\b|\bnot measured\b", line, re.IGNORECASE)]
        self.assertEqual(len(lines), 1, f"§S2: one line names it unmeasured; stdout:\n{proc.stdout}")


class CoverageCheckVerdictTest(CoverageCheckFixture):
    """§S2 — the exact comparison against the previous gate's total: the sum of every file row of
    the saved run's last envelope."""

    def test_an_equal_total_exits_0(self):
        proc = self.run_tool("coverage.lcov")
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_an_equal_ratio_with_other_figures_exits_0(self):
        self.baseline(40, 72)
        self.assertEqual(self.run_tool("coverage.lcov").returncode, 0)

    def test_a_higher_total_exits_0(self):
        self.baseline(19, 36)
        self.assertEqual(self.run_tool("coverage.lcov").returncode, 0)

    def test_a_lower_total_exits_1_naming_both_figures_on_stderr(self):
        # 21/36 is split over two rows (11/18 and 10/18): only their sum names it.
        self.baseline(21, 36)
        proc = self.run_tool("coverage.lcov")
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertRegex(proc.stderr, _figure(20, 36), "§S2: the measured total")
        self.assertRegex(proc.stderr, _figure(21, 36), "§S2: the baseline, summed over every row")
        self.assertIn(self.BASELINE, proc.stderr, "the baseline file the figure came from")

    def test_the_baseline_sums_every_file_row_not_one(self):
        # First row alone 0/10 (would pass), last alone 21/26 (a drop naming 21/26): the sum is
        # 21/36, a drop naming 21/36.
        rows = (("modelb_axi/cli.py", 0, 10), ("scripts/worktree-flow.py", 21, 26))
        self.write(self.BASELINE, _saved_run(_envelope(_coverage(rows))))
        proc = self.run_tool("coverage.lcov")
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertRegex(proc.stderr, _figure(21, 36))
        self.assertNotRegex(proc.stderr, _figure(21, 26))

    def test_equal_rounded_percents_with_a_lower_exact_ratio_exit_1(self):
        # 24/36 and 667/1000 both print 66.7; 24/36 is the lower ratio.
        self.write("coverage.lcov", _lcov((("modelb_axi/cli.py", 10, 15),
                                           ("modelb_axi/deploy.py", 4, 6),
                                           ("scripts/worktree-flow.py", 2, 3),
                                           ("hooks-src/scripts/block-direct-python-test", 4, 6),
                                           ("workflows-src/stamp_version.py", 2, 3),
                                           ("tools/other.py", 2, 3))))
        self.baseline(667, 1000)
        proc = self.run_tool("coverage.lcov")
        self.assertEqual(f"{100 * 24 / 36:.1f}", f"{100 * 667 / 1000:.1f}", "precondition")
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertRegex(proc.stderr, _figure(24, 36))
        self.assertRegex(proc.stderr, _figure(667, 1000))
        self.baseline(2, 3)
        self.assertEqual(self.run_tool("coverage.lcov").returncode, 0, "the same ratio passes")

    def test_the_last_envelope_of_the_saved_output_is_the_baseline(self):
        earlier = _envelope(_coverage(_split(0, 36)))
        last = _envelope(_coverage(_split(21, 36)))
        self.write(self.BASELINE, _saved_run(earlier, last))
        proc = self.run_tool("coverage.lcov")
        self.assertEqual(proc.returncode, 1, "21/36, the last envelope, is above the measured 20/36")
        self.assertRegex(proc.stderr, _figure(21, 36))
        self.write(self.BASELINE, _saved_run(last, earlier))
        self.assertEqual(self.run_tool("coverage.lcov").returncode, 0, "now 0/36 is the last")

    def test_baseline_is_required_and_the_file_it_names_is_read_never_agents_md(self):
        self.write("AGENTS.md", "# Fixture\n\nCoverage baseline: 30/36 lines.\n")
        missing = self.run_tool("coverage.lcov", baseline=None)
        self.assertEqual(missing.returncode, 2, "§S2: --baseline is required")
        self.assertIn("--baseline", missing.stderr)
        self.assertEqual(missing.stdout, "", "no table without a baseline")
        self.baseline(10, 36, rel="runs/other.out")
        self.assertEqual(self.run_tool("coverage.lcov", baseline="runs/other.out").returncode, 0,
                         "10/36 is read, not AGENTS.md's 30/36")
        self.baseline(30, 36, rel="runs/other.out")
        self.assertEqual(self.run_tool("coverage.lcov", baseline="runs/other.out").returncode, 1)


class CoverageCheckErrorTest(CoverageCheckFixture):
    """§S2 — the lcov side's exit 2, its reason on stderr."""

    def test_a_missing_lcov_exits_2_naming_it(self):
        proc = self.run_tool("missing.lcov")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("missing.lcov", proc.stderr)

    def test_an_lcov_with_no_records_exits_2(self):
        self.write("coverage.lcov", "")
        proc = self.run_tool("coverage.lcov")
        self.assertEqual(proc.returncode, 2)
        self.assertRegex(proc.stderr, re.compile(r"record", re.IGNORECASE))

    def test_a_record_outside_every_area_exits_2_naming_it(self):
        self.write("coverage.lcov", _lcov(KNOWN + (("docs/notes.py", 1, 2),)))
        proc = self.run_tool("coverage.lcov")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("docs/notes.py", proc.stderr)

    def test_a_record_outside_the_projects_areas_exits_2(self):
        self.write("pyproject.toml", _pyproject(source=["pkg"], omit=[]))
        self.write("pkg/a.py", "")
        self.write("coverage.lcov", _lcov((("pkg/a.py", 1, 2),) + KNOWN))
        proc = self.run_tool("coverage.lcov")
        self.assertEqual(proc.returncode, 2, "§S2: modelb_axi is no area of this config")
        self.assertIn("modelb_axi/", proc.stderr)


#: A conforming saved run: its rows sum to the known total, so the tool passes on it.
GOOD_ROWS = _split(*KNOWN_TOTAL)


class CoverageCheckBaselineErrorTest(CoverageCheckFixture):
    """§S2 — exit 2 when the saved run cannot give the previous gate's total: one test per rule,
    each row one change from a conforming saved run. Every exit 2 stops before the table."""

    def assert_exit_2(self, text: str, *facts: str) -> subprocess.CompletedProcess:
        self.write(self.BASELINE, text)
        proc = self.run_tool("coverage.lcov")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertEqual(proc.stdout, "", "no table, no verdict")
        for fact in facts:
            self.assertIn(fact, proc.stderr)
        return proc

    def test_the_conforming_saved_run_passes(self):
        self.write(self.BASELINE, _saved_run(_envelope(_coverage(GOOD_ROWS))))
        proc = self.run_tool("coverage.lcov")
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_a_missing_baseline_file_exits_2_naming_it(self):
        proc = self.run_tool("coverage.lcov", baseline="runs/absent.out")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout, "")
        self.assertIn("runs/absent.out", proc.stderr)

    def test_a_baseline_holding_no_axi_envelope_exits_2(self):
        cases = (
            ("an empty file", ""),
            ("the human summary alone", f"run: ok=True {EVENT} test passed=3 failed=0\n"),
            ("an indented axi: line", _saved_run(
                "".join("  " + line + "\n"
                        for line in _envelope(_coverage(GOOD_ROWS)).splitlines()))),
            ("axi: with a value", _saved_run(_envelope(_coverage(GOOD_ROWS)).replace(
                "axi:\n", "axi: run\n", 1))),
        )
        for name, text in cases:
            with self.subTest(case=name):
                self.assert_exit_2(text, "axi:")

    def test_a_baseline_envelope_that_does_not_decode_exits_2(self):
        good = _envelope(_coverage(GOOD_ROWS))
        cases = (
            ("a table declaring more rows than it carries",
             good.replace("files[2]{", "files[3]{")),
            ("a row with a cell missing",
             good.replace(f"modelb_axi/cli.py,{_cell('linesPercent', *GOOD_ROWS[0])},",
                          "modelb_axi/cli.py,")),
            ("a duplicate key", good.replace("  verb: run\n", "  verb: run\n  verb: run\n")),
            ("an unterminated quoted string", good.replace("  tier: none\n", '  tier: "none\n')),
        )
        for name, envelope in cases:
            with self.subTest(case=name):
                self.assertNotEqual(envelope, good, "precondition: the change applies")
                self.assert_exit_2(_saved_run(envelope), "TOON line")

    def test_a_baseline_envelope_that_is_not_ok_exits_2_carrying_its_error(self):
        coverage = _coverage(GOOD_ROWS)
        cases = (
            ("ok false", _envelope(coverage, ok="false", extra="  error: no-such-event\n"),
             ("no-such-event",)),
            ("ok absent", _envelope(coverage, ok=None), ()),
            ("ok a string", _envelope(coverage, ok='"true"'), ()),
        )
        for name, envelope, facts in cases:
            with self.subTest(case=name):
                self.assert_exit_2(_saved_run(envelope), self.BASELINE, *facts)

    def test_a_baseline_with_no_coverage_files_list_exits_2(self):
        cases = (
            ("no coverage block", _envelope("")),
            ("a coverage block with no files", _envelope("  coverage:\n    lines: 93\n")),
            ("a null coverage", _envelope("  coverage: null\n")),
            ("files not a list", _envelope("  coverage:\n    lines: 93\n    files: none\n")),
        )
        for name, envelope in cases:
            with self.subTest(case=name):
                self.assert_exit_2(_saved_run(envelope), self.BASELINE)

    def test_a_baseline_that_does_not_list_every_file_exits_2(self):
        cases = (
            ("moreFiles non-zero", _coverage(GOOD_ROWS, more_files=3)),
            ("fileCount above the rows", _coverage(GOOD_ROWS, file_count=5)),
            ("fileCount below the rows", _coverage(GOOD_ROWS, file_count=1)),
        )
        for name, coverage in cases:
            with self.subTest(case=name):
                self.assert_exit_2(_saved_run(_envelope(coverage)), self.BASELINE)

    def test_a_file_row_lacking_lines_covered_or_lines_total_exits_2(self):
        cases = (
            ("no linesCovered column",
             _coverage(GOOD_ROWS, columns=tuple(c for c in FILE_COLUMNS if c != "linesCovered"))),
            ("no linesTotal column",
             _coverage(GOOD_ROWS, columns=tuple(c for c in FILE_COLUMNS if c != "linesTotal"))),
            ("a null linesTotal", _coverage((GOOD_ROWS[0], ("scripts/worktree-flow.py", 0, None)))),
            ("a null linesCovered", _coverage((GOOD_ROWS[0], ("scripts/worktree-flow.py", None, 4)))),
        )
        for name, coverage in cases:
            with self.subTest(case=name):
                self.assert_exit_2(_saved_run(_envelope(coverage)), self.BASELINE)

    def test_an_impossible_baseline_sum_exits_2_naming_it(self):
        cases = (
            ("a total of 0", (("modelb_axi/cli.py", 0, 0), ("scripts/worktree-flow.py", 0, 0)),
             "0/0"),
            ("no file rows", (), "0/0"),
            ("covered above total", (("modelb_axi/cli.py", 5, 2), ("scripts/worktree-flow.py", 1, 1)),
             "6/3"),
        )
        for name, rows, figure in cases:
            with self.subTest(case=name):
                proc = self.assert_exit_2(_saved_run(_envelope(_coverage(rows))), self.BASELINE)
                self.assertRegex(proc.stderr, _figure(*map(int, figure.split("/"))))


class CoverageCheckWritesNothingTest(CoverageCheckFixture):
    """§S2 — the tool writes nothing: the temp root is unchanged after a pass, a drop and an
    error."""

    def test_the_temp_root_is_unchanged_after_every_verdict(self):
        before = _snapshot(self.root)
        self.assertEqual(self.run_tool("coverage.lcov").returncode, 0)
        self.assertEqual(_snapshot(self.root), before, "after exit 0")
        lower = self.baseline(21, 36)
        before = _snapshot(self.root)
        self.assertEqual(self.run_tool("coverage.lcov").returncode, 1)
        self.assertEqual(_snapshot(self.root), before, "after exit 1")
        lower.write_text("# no envelope\n", encoding="utf-8")
        before = _snapshot(self.root)
        self.assertEqual(self.run_tool("coverage.lcov").returncode, 2)
        self.assertEqual(_snapshot(self.root), before, "after exit 2")


def _imported_top_level_modules(source: str) -> set[str]:
    """The top-level module of every absolute import in ``source``."""
    names = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


class CoverageCheckStdlibTest(unittest.TestCase):
    """§S2, stdlib — the tool imports only the standard library and Model B's own ``modelb_axi``
    (its TOON decoder), which imports only the standard library in turn; its first line is the
    ``env`` shebang."""

    def test_the_import_scan_bites_on_a_third_party_import(self):
        source = "import os\nfrom coverage import Coverage\nimport xml.dom\nfrom . import x\n"
        self.assertEqual(_imported_top_level_modules(source) - set(sys.stdlib_module_names),
                         {"coverage"})

    def test_the_tool_imports_only_the_standard_library_and_the_stdlib_toon_decoder(self):
        # MIGRATED by the 2026-12-19 chore: the tool now reads the baseline envelope with
        # ``modelb_axi.toon``; was test_the_tool_imports_only_the_standard_library.
        self.assertTrue(TOOL.is_file(), "§S2: tools/coverage-check.py exists")
        imported = _imported_top_level_modules(TOOL.read_text(encoding="utf-8"))
        self.assertIn("tomllib", imported, "§S2: the areas are read with tomllib")
        self.assertEqual(sorted(imported - set(sys.stdlib_module_names)), ["modelb_axi"])
        toon = REPO_ROOT / "modelb_axi" / "toon.py"
        self.assertEqual(sorted(_imported_top_level_modules(toon.read_text(encoding="utf-8"))
                                - set(sys.stdlib_module_names)), [],
                         "the decoder the tool imports is stdlib-only too")

    def test_the_tools_first_line_is_the_env_python3_shebang(self):
        self.assertTrue(TOOL.is_file(), "§S2: tools/coverage-check.py exists")
        first = TOOL.read_text(encoding="utf-8").splitlines()[0]
        self.assertEqual(first, "#!/usr/bin/env python3")


# ------------------------------------------------------------------- §S5 ----


class AgentsMdMapDetectorTest(unittest.TestCase):
    """§S5 — :func:`map_findings`, both ways on synthetic text, each element alone."""

    def test_the_conforming_text_passes(self):
        self.assertEqual(map_findings(GOOD_AGENTS), [])

    def test_each_element_bites_alone(self):
        cases = (
            (TOOLS_ROW, "| `tools/` | Repo-only tools, never deployed:", "| `tools/` | Tools:"),
            (TOOLS_ROW, "| `tools/` |", "| `toolsx/` |"),
            (DEV_COMMAND, "python3 tools/coverage-check.py test-reports/vidushi-mdb/coverage.lcov   #",
             "python3 tools/other.py   #"),
            (COVERAGE_TABLES, " and `[tool.coverage.report]` (`omit`)", ""),
            (FORCE_INCLUDE, "or it will not ship in the wheel.**", "or it may not ship.**"),
        )
        for name, old, new in cases:
            with self.subTest(element=name, old=old):
                self.assertEqual(GOOD_AGENTS.count(old), 1, old)
                self.assertEqual(map_findings(GOOD_AGENTS.replace(old, new)), [name])

    def test_the_tools_row_counts_only_in_key_directories(self):
        row = "| `tools/` | Repo-only tools, never deployed: `coverage-check.py`, the gate's coverage check |\n"
        moved = GOOD_AGENTS.replace(row, "").replace("## Important Files\n\n",
                                                     "## Important Files\n\n" + row + "\n")
        self.assertIn(TOOLS_ROW, map_findings(moved))


class AgentsMdMapTest(unittest.TestCase):
    """§S5 — the real ``AGENTS.md``'s map."""

    @classmethod
    def setUpClass(cls):
        cls.findings = map_findings(AGENTS_MD.read_text(encoding="utf-8"))

    def test_key_directories_names_tools_as_repo_only_and_never_deployed(self):
        self.assertNotIn(TOOLS_ROW, self.findings)

    def test_development_commands_show_the_check_tool(self):
        self.assertNotIn(DEV_COMMAND, self.findings)

    def test_important_files_name_the_two_coverage_tables(self):
        self.assertNotIn(COVERAGE_TABLES, self.findings)

    def test_the_force_include_sentence_is_unchanged(self):
        self.assertNotIn(FORCE_INCLUDE, self.findings)


# ----------------------------------------------------------------- "Model B deltas" ----

PYTHON_REFERENCE = REPO_ROOT / "skills-src" / "crucible" / "references" / "python.md"
PYTHON_REFERENCE_REL = "skills-src/crucible/references/python.md"

# REVERSED at CR-MDB-108 §S8 (CR-CRU-192; user 2026-11-30). CR-MDB-073 §S4 required these three
# deltas in the python reference; they describe the 0.4.0 client's coverage procedure, and the
# 0.5.0 client replaces it: its default source is the project's ``[tool.coverage.run]``, it erases
# stale data itself, and subprocess coverage needs coverage.py 7.14. Each is now a finding when the
# reference still carries it. The new statement is prose, reviewed, not tested (AC7; PRD D6).
DELTA_COV_SOURCE = "--cov-source passed to the client (its default is the project's coverage config)"
DELTA_SUBPROCESS = "coverage.py 7.10 as subprocess coverage's floor (the 0.5.0 floor is 7.14)"
DELTA_STALE_DATA = ("a hand-erase of .coverage and .coverage.* before a coverage run (the client "
                    "erases stale data itself)")


def _delta_unit(unit: str) -> str:
    """A unit read for the retired-delta checks: :func:`_flat` (``*`` kept) with curly quotes
    straightened."""
    return _flat(unit).replace("’", "'").replace("‘", "'")


#: §S8 — each retired delta as ``(name, regexes, exemption)``: ONE unit (a bullet with its
#: continuation lines, a fenced line or a paragraph) ANYWHERE in the python reference matching
#: every regex of a delta is a finding, unless it matches the delta's ``exemption``. A removal the
#: client does itself (``itself``, or the client as the remover) is not a hand-erase.
DELTA_CHECKS = (
    (DELTA_COV_SOURCE, (r"(?<![\w-])--cov-source(?![\w-])",), None),
    (DELTA_SUBPROCESS, (r"\bcoverage\.py (?:(?:>=|≥) ?)?7\.10(?!\d|\.\d)",), None),
    (DELTA_STALE_DATA, (
        r"(?<![\w.])\.coverage(?![\w.*])",
        r"\.coverage\.\*",
        REMOVAL[2].pattern,
        r"\bbefore\b[^.;]{0,40}\bcoverage run\b",
    ), r"\bitself\b|\bthe client\b[^.;]{0,20}\b(?:rm|remove[sd]?|delete[sd]?|erase[sd]?)\b"),
)


def deltas_findings(text: str) -> list[str]:
    """§S8: the name of every retired :data:`DELTA_CHECKS` delta some unit of ``text`` (the whole
    python reference, fences included) still carries, in order."""
    found = [_delta_unit(u) for u in units(text)]
    return [name for name, rxs, exempt in DELTA_CHECKS
            if any(all(re.search(rx, u) for rx in rxs)
                   and not (exempt and re.search(exempt, u)) for u in found)]


#: The python reference's head, before its "Model B deltas" bullets on coverage.
PYTHON_REFERENCE_HEAD = (
    "# Crucible — Python stack (thin router)\n\n"
    "**Authority:** the Model-B-owned bundled skill `crucible-report-python`\n"
    "(`skills-src/crucible-report-python/`, deployed by the modelb-axi installer)\n"
    "— the full verb surface (`test --tests <dotted.path>`, `regression\n"
    "[--coverage]`, `check`, `auto-ingest` (recovery only), gates), endpoint routing,\n"
    "venv/interpreter rules, and report locations live THERE. Read it before\n"
    "running anything.\n\n"
    "Model B deltas only:\n\n"
    "- Client: `~/.crucible/clients/python-crucible.py` — Crucible's installed\n"
    "  client, listed in `~/.crucible/crucible-clients.json`; a project runs the\n"
    "  installed client (see the `crucible` skill).\n"
    "- Agent naming: `CR-<ACRONYM>-NNN-<cycle id>-<ROLE>` for TDD-role agents;\n"
    "  `<agent-type>-<project>` for orchestrators. Pass `--agent` and\n"
    "  `--project-dir` explicitly.\n")
#: CR-MDB-073 §S4's three bullets — the 0.4.0 procedure, one line each so a test can take one.
OLD_COV_SOURCE_BULLET = (
    "- Coverage: pass `--cov-source` to `regression --coverage` and `pre-merge-gate`, naming the "
    "project's own packages and directories, because the client's default names Crucible's own "
    "(`crucible_axi,clients`).\n")
OLD_SUBPROCESS_BULLET = (
    "- Subprocesses: scripts the tests run as subprocesses are measured only with coverage.py 7.10 "
    "or later and `patch = [\"subprocess\"]` in the project's coverage config, and only in a child "
    "whose interpreter has coverage.py and inherits the environment.\n")
OLD_STALE_DATA_BULLET = (
    "- Stale data: remove the reports directory's `.coverage` and every `.coverage.*` before a "
    "coverage run, because a stale data file is merged into the next run's figures.\n")
OLD_DELTA_BULLETS = OLD_COV_SOURCE_BULLET + OLD_SUBPROCESS_BULLET + OLD_STALE_DATA_BULLET
OLD_PYTHON_REFERENCE = PYTHON_REFERENCE_HEAD + OLD_DELTA_BULLETS
#: A synthetic sample of the 0.5.0 statement, for the detector's proofs only (no pin of prose).
NEW_DELTA_BULLETS = (
    "- Coverage: `regression --coverage` and `pre-merge-gate` measure the sources the project's "
    "`[tool.coverage.run]` names, by default, and the client erases stale coverage data itself.\n"
    "- Subprocesses: scripts the tests run as subprocesses are measured only with coverage.py 7.14 "
    "or later and `patch = [\"subprocess\"]` in the project's coverage config.\n")
NEW_PYTHON_REFERENCE = PYTHON_REFERENCE_HEAD + NEW_DELTA_BULLETS
ALL_DELTAS = [DELTA_COV_SOURCE, DELTA_SUBPROCESS, DELTA_STALE_DATA]


# ------------------------------------------------------------------- §S8 ----


class PythonReferenceDeltasDetectorTest(unittest.TestCase):
    """§S8 (REVERSED from CR-MDB-073 §S4) — :func:`deltas_findings`, both ways on synthetic
    text, each retired delta alone."""

    def test_the_conforming_text_passes(self):
        self.assertEqual(deltas_findings(NEW_PYTHON_REFERENCE), [])

    def test_the_0_4_0_python_reference_carries_every_retired_delta(self):
        self.assertEqual(deltas_findings(OLD_PYTHON_REFERENCE), ALL_DELTAS)

    def test_each_retired_delta_bites_alone(self):
        for name, bullet in ((DELTA_COV_SOURCE, OLD_COV_SOURCE_BULLET),
                             (DELTA_SUBPROCESS, OLD_SUBPROCESS_BULLET),
                             (DELTA_STALE_DATA, OLD_STALE_DATA_BULLET)):
            with self.subTest(delta=name):
                self.assertEqual(deltas_findings(NEW_PYTHON_REFERENCE + bullet), [name])

    def test_cov_source_bites_anywhere_in_the_reference_fenced_or_not(self):
        fenced = ("\n## Gate\n\n```bash\npython3 ~/.crucible/clients/python-crucible.py "
                  "pre-merge-gate --cov-source pkg,scripts --agent X\n```\n")
        head = NEW_PYTHON_REFERENCE.replace("[--coverage]`", "[--coverage --cov-source]`")
        equals = NEW_PYTHON_REFERENCE + "\nRun `regression --coverage --cov-source=pkg`.\n"
        for where, text in (("a fenced command", NEW_PYTHON_REFERENCE + fenced),
                            ("the head, outside the deltas", head), ("the = form", equals)):
            with self.subTest(where=where):
                self.assertNotEqual(text, NEW_PYTHON_REFERENCE)
                self.assertEqual(deltas_findings(text), [DELTA_COV_SOURCE])

    def test_a_flag_sharing_the_prefix_is_not_cov_source(self):
        text = NEW_PYTHON_REFERENCE + "\nThe client's `--cov-sources-from` reads nothing.\n"
        self.assertEqual(deltas_findings(text), [])

    def test_only_the_7_10_floor_bites_and_at_a_sentence_end_too(self):
        for floor, expected in (("coverage.py 7.10.", [DELTA_SUBPROCESS]),
                                ("coverage.py >= 7.10 only", [DELTA_SUBPROCESS]),
                                ("coverage.py 7.100 or later", []),
                                ("coverage.py 7.10.1 or later", [])):
            with self.subTest(floor=floor):
                text = NEW_PYTHON_REFERENCE.replace("coverage.py 7.14 or later", floor)
                self.assertNotEqual(text, NEW_PYTHON_REFERENCE)
                self.assertEqual(deltas_findings(text), expected)

    def test_the_clients_own_erase_is_not_a_hand_erase(self):
        for said in ("- Stale data: the client removes the reports directory's `.coverage` and "
                     "every `.coverage.*` before a coverage run.\n",
                     "- Stale data: `.coverage` and every `.coverage.*` are removed by the client "
                     "itself before a coverage run.\n"):
            with self.subTest(said=said):
                self.assertEqual(deltas_findings(NEW_PYTHON_REFERENCE + said), [])

    def test_a_hand_erase_counts_only_within_one_unit(self):
        split = OLD_STALE_DATA_BULLET.replace(" before a coverage run", ".\n\nThen a coverage run")
        self.assertNotEqual(split, OLD_STALE_DATA_BULLET)
        self.assertEqual(deltas_findings(NEW_PYTHON_REFERENCE + split), [])

    def test_the_conforming_text_passes_the_skill_guards(self):
        """The contract is satisfiable: the conforming sample trips none of the guards over
        ``skills-src/`` that §S8's new text must keep green."""
        text = NEW_PYTHON_REFERENCE
        self.assertEqual(runner_findings(text), [], "the raw-runner guard")
        self.assertEqual(axi_findings(text), [], "the AXI-envelope guard")
        self.assertEqual(_registry_names_named(PYTHON_REFERENCE_REL, text), [],
                         "the registry-key detector")
        self.assertEqual(manual_run_findings(text), [], "the client-run rule's manual-run phrases")
        self.assertIn("~/.crucible/clients/python-crucible.py", text, "the installed client")
        tmp, root = _fixture_tree({PYTHON_REFERENCE_REL: text})
        with tmp:
            hits = _anchoring_hits(root, ("skills-src",))
        self.assertEqual(hits, [], "the client-path anchoring gate")


class PythonReferenceDeltasTest(unittest.TestCase):
    """§S8 (REVERSED from CR-MDB-073 §S4) — the real ``skills-src/crucible/references/python.md``
    carries none of the 0.4.0 coverage procedure's deltas."""

    @classmethod
    def setUpClass(cls):
        cls.findings = deltas_findings(PYTHON_REFERENCE.read_text(encoding="utf-8"))

    def test_the_python_reference_passes_no_cov_source(self):
        # REVERSED at CR-MDB-108 §S8: was
        # test_cov_source_names_the_projects_own_sources_beside_the_clients_crucible_default.
        self.assertNotIn(DELTA_COV_SOURCE, self.findings)

    def test_the_python_reference_states_no_coverage_7_10_floor(self):
        # REVERSED at CR-MDB-108 §S8: was
        # test_subprocesses_need_coverage_7_10_the_subprocess_patch_and_a_child_with_coverage.
        self.assertNotIn(DELTA_SUBPROCESS, self.findings)

    def test_the_python_reference_asks_for_no_hand_erase_of_stale_coverage_data(self):
        # REVERSED at CR-MDB-108 §S8: was
        # test_the_stale_coverage_data_is_removed_before_a_coverage_run.
        self.assertNotIn(DELTA_STALE_DATA, self.findings)


if __name__ == "__main__":
    unittest.main()
