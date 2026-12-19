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

import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests._helpers import REPO_ROOT


TOOL = REPO_ROOT / "tools" / "coverage-check.py"

#: §S1 — ``[tool.coverage.run]`` and ``[tool.coverage.report]``, exactly.
SOURCE = ["modelb_axi", "scripts", "hooks-src/scripts", "workflows-src", "tools"]
OMIT = ["scripts/toon.py"]


# ------------------------------------------------------------------ helpers ----


# ----------------------------------------------------------------- §S5 checks ----


# ------------------------------------------------------- synthetic AGENTS.md ----


# ------------------------------------------------------------------- §S1 ----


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


# ------------------------------------------------------------------- §S5 ----


# ----------------------------------------------------------------- "Model B deltas" ----


# ------------------------------------------------------------------- §S8 ----


if __name__ == "__main__":
    unittest.main()
