"""A scaffolded project's setup lives in its root ``AGENTS.md``; ``init`` writes no queue README
(CR-MDB-048 §S2; PRD D3.2 and D10.2, rulings 1–6 of 2026-10-02).

Contract: ``docs/changes/CR-MDB-048-board-holds-the-queue.md`` §S2 and its acceptance criteria.

Class map:

- ``ScaffoldDocsChangesTest`` — ``init`` (standalone and monorepo, solo and multi) writes no
  ``docs/changes/README.md`` and writes an empty ``docs/changes/.gitkeep``; ``plan_files`` and
  the envelope's ``planned`` list ``.gitkeep`` and not the README; ``emitted`` matches the files
  on disk — on a real run and after a mid-emission failure (CR-MDB-033); ``--dry-run`` writes
  nothing; the scaffold commit carries ``.gitkeep``.
- ``RootSetupSectionTest`` — the root ``AGENTS.md`` has exactly one ``## Setup`` section carrying
  every setup task the README carried: the dated scaffold line, the Crucible registration (its
  absent-tool remediation first, CR-MDB-045), in multi mode the Sandesh and direnv task
  (CR-MDB-047, its absent-tool remediation first), and the ``REPO_OWNER`` check; no sub-project
  ``AGENTS.md`` has one.
- ``RootHeaderLinesTest`` — Design contract and Evidence base as fill-in lines, Ontology citing
  ``~/.agents/skills/model-b/SKILL.md``; no target release; no queue table.
- ``RootWorkflowRulesTest`` — the Workflow rules name the Crucible board as the holder of the
  queue and the execution state, ``docs/changes/`` as the specs' home, and point the manual
  registrations to the Setup section; no README anywhere in the root ``AGENTS.md``.
- ``SetupReadersTest`` — ``init``'s stderr note after a write, ``setup_required``'s note and
  ``project_schema.toml``'s ``readers``/``step`` entries that named the queue README name the
  Setup section; ``setup_required`` keeps its shape and keys.
- ``RegistrationWordsTest`` — CR-MDB-106 §S3 (AC5): the registration task names
  ``modelb-axi init --register`` and ``project-create … --write-env`` with no "manual in scaffold
  v1" and no pasted key; the multi-mode Sandesh task names bootstrap as registering the address.
- ``SetupDetectorsOnSyntheticTextTest`` — each phrase-level detector below proven on synthetic
  text, both ways.
- ``EmitPlanLayoutTest`` — ``_emit_plan`` keeps no double blank line where its ``label`` was
  removed; the blank-line detector proven on synthetic text.
- ``ProjectTrustContractLineTest`` / ``ProjectTrustLineDetectorTest`` — CR-MDB-095 §S3.2 (AC5,
  §S4.7): the scaffolded capability contract's "project trust (Pi)" line says ``init`` and
  ``modelb-axi agents`` record the project root as trusted unless a saved ``false`` stands, and
  otherwise names ``/trust`` in Pi from the project root; its detector proven both ways.
- ``RootSetupArduinoKeysTaskTest`` — CR-MDB-084 §S4/AC2: an arduino project's Setup section
  carries the §S4.1 task byte for byte, once, directly after the direnv task and before the git
  flow task; a python or rust project's ``AGENTS.md`` names no ``ARDUINO_`` key.

Rules are checked phrase-level within ONE bullet, table row or paragraph (a "unit", as
``tests.test_board_holds_the_queue.units`` splits them), on normalised text; never line numbers.

Isolation (NON-NEGOTIABLE): every ``init`` runs in process in the sandbox of
``tests.test_init_tool_verdicts`` — a hand-written ``install.toml`` under a per-test temp
``MODELB_HOME``, ``HOME`` and ``PI_CODING_AGENT_DIR`` pinned to per-test temp dirs. No test reads
the real ``~/.local/share/modelb``, ``~/.pi`` or ``~/.crucible``.

Stdlib only.
"""

import datetime
import inspect
import re
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from modelb_axi import requirements as requirements_data
from modelb_axi import scaffold
from modelb_axi.requirements import REQUIREMENTS
from tests import test_init_tool_verdicts as _verdicts
from tests._helpers import (
    GIT_FLOW_ID,
    git_flow_calls,
    md_section,
    registration_route_findings,
    requirement_row,
    retired_registration_words,
)
from tests.test_board_holds_the_queue import norm_units, units, units_with
from tests.test_bootstrap_shutdown_registry import normalise

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = REPO_ROOT / "modelb_axi" / "project_schema.toml"

README = "docs/changes/README.md"
GITKEEP = "docs/changes/.gitkeep"
SUBS = ("a", "b")
MONOREPO = "monorepo:" + ",".join(SUBS)
MULTI = "multi:2"
PROJECT = _verdicts.DERIVED_CHANNEL
ONTOLOGY_PATH = "~/.agents/skills/model-b/SKILL.md"
#: The rendered orchestrator labels of the sandboxed ``init`` (§S3.1: ``vidushi-<token>`` solo,
#: ``Mainline-<token>`` multi) — the ``<label>`` CR-MDB-057 §S3's project-meta task named.
#: MIGRATED at CR-MDB-118 (§S1.2): the task now names ``"$WORKFLOW_ORCHESTRATOR"``
#: (:data:`ORCHESTRATOR_REF`) and never registers or writes under one of these literal names.
SOLO_LABEL = f"vidushi-{_verdicts.TOKEN}"
MULTI_LABEL = f"Mainline-{_verdicts.TOKEN}"
#: CR-MDB-118 §S1.2: the orchestrator id the ``project-meta`` task passes, the variable itself.
ORCHESTRATOR_REF = '"$WORKFLOW_ORCHESTRATOR"'

#: A ``## Setup`` heading (any suffix after a word boundary), outside fenced code.
SETUP_HEADING = re.compile(r"^##\s+Setup\b")
_FENCE_LINE = re.compile(r"^\s*(```|~~~)")
#: "the Setup section" / "the ``## Setup`` section" / "AGENTS.md's Setup section", normalised.
SETUP_SECTION_RE = re.compile(r"\bsetup\b.{0,15}\bsection\b")
#: The schema entries that named the queue README before CR-MDB-048, and the field that did.
README_NAMING_ENTRIES = (("PROJECT_NAME", "readers"), ("CRUCIBLE_PROJECT_KEY", "step"),
                         ("SANDESH_PROJECT", "readers"))


def _remediation(requirement_id: str) -> str:
    return next(r for r in REQUIREMENTS if r["id"] == requirement_id)["remediation"]


# ------------------------------------------------------------------ detectors ----

def setup_heading_count(text: str) -> int:
    """How many ``## Setup`` headings ``text`` has outside fenced code."""
    fenced, count = False, 0
    for line in text.splitlines():
        if _FENCE_LINE.match(line):
            fenced = not fenced
        elif not fenced and SETUP_HEADING.match(line):
            count += 1
    return count


def setup_body(text: str) -> str:
    """The ``## Setup`` section of ``text`` (heading to the next ``## ``), or ``""``."""
    for line in text.splitlines():
        if SETUP_HEADING.match(line):
            return md_section(text, line)
    return ""


def _remediation_first(unit: str, remediation: str, anchor: str, label: str) -> list[str]:
    rem = normalise(remediation)
    if rem not in unit:
        return [f"{label}: the absent tool's remediation {remediation!r} is not named: {unit!r}"]
    if unit.index(rem) > unit.index(anchor):
        return [f"{label}: the remediation does not come first: {unit!r}"]
    return []


def _registration_tasks(body: str) -> list[str]:
    """The normalised units of ``body`` that are a Crucible registration task: they name
    ``CRUCIBLE_PROJECT_KEY`` and a registration. The ``project-meta`` task (CR-MDB-057 §S3)
    registers the orchestrator and names the key it does not mirror, but it is not a
    registration task, so a unit naming ``project-meta`` is not counted."""
    return [u for u in units_with(body, r"crucible_project_key", r"\bregist")
            if "project-meta" not in u]


#: CR-MDB-057 §S3: the ``project-meta`` task leaves ``CRUCIBLE_PROJECT_KEY`` out, in words.
_KEY_NOT_MIRRORED = re.compile(
    r"\b(?:except|excluding|other than|but not|not|never|without)\b.{0,40}crucible_project_key"
    r"|crucible_project_key.{0,40}\b(?:is not|isn't|is never|not|never)\b")
#: CR-MDB-082 §S5.5 (R7): the task leaves ``MODELB_VERSION`` out too, in words, beside
#: ``CRUCIBLE_PROJECT_KEY``.
_VERSION_NOT_MIRRORED = re.compile(
    r"\b(?:except|excluding|other than|but not|not|never|without)\b.{0,80}modelb_version"
    r"|modelb_version.{0,40}\b(?:is not|isn't|is never|not|never)\b")


def project_meta_task_findings(body: str, *, label: str, multi: bool, project: str,
                               crucible_absent: bool = False) -> list[str]:
    """What the Setup section ``body`` lacks of CR-MDB-057 §S3's ``project-meta`` task: ONE
    task, the unit directly after the Crucible registration task (and before the Sandesh task
    in multi mode), that registers the orchestrator (``register --agent <label> --role
    ORCHESTRATOR``), then mirrors the root ``.env``'s keys with ``project-meta --set … --agent
    <label>`` — ``CRUCIBLE_PROJECT_KEY`` left out, in words, and never ``--set`` — and is re-run
    whenever ``.env`` changes; ``<label>`` is the project's real orchestrator label; the
    Crucible remediation comes first when Crucible is absent.

    MIGRATED at CR-MDB-118 (§S1.2): the task registers and writes under
    ``"$WORKFLOW_ORCHESTRATOR"`` (:data:`ORCHESTRATOR_REF`), never under ``label``, the
    project's literal orchestrator name, nor the ``<label>`` placeholder."""
    out: list[str] = []
    literal = label.lower()
    label = normalise(ORCHESTRATOR_REF)
    all_units = norm_units(body)
    tasks = [i for i, u in enumerate(all_units) if "project-meta" in u]
    if len(tasks) != 1:
        return [f"want one project-meta task, found {len(tasks)}"]
    at, task = tasks[0], all_units[tasks[0]]
    registration = [i for i, u in enumerate(all_units) if u in _registration_tasks(body)]
    if len(registration) != 1 or at != registration[0] + 1:
        out.append(f"the project-meta task is not directly after the registration task: {task!r}")
    if multi:
        mainline = f"mainline - {project.lower()}"
        sandesh = [i for i, u in enumerate(all_units) if mainline in u]
        if not sandesh or at > sandesh[0]:
            out.append("the project-meta task does not come before the Sandesh task")
    register = f"register --agent {label} --role orchestrator"
    if register not in task:
        out.append(f"the task does not register the orchestrator ({register!r}): {task!r}")
    if not re.search(r"project-meta --set\b.*--agent " + re.escape(label) + r"(?![\w-])", task):
        out.append(f"the task does not write with project-meta --set … --agent {label}: {task!r}")
    if register in task and "project-meta" in task and task.index(register) > task.index(
            "project-meta"):
        out.append("the task does not register the orchestrator before project-meta")
    if not re.search(r"\.env(?!\.local)\b", task):
        out.append(f"the task does not name the root .env: {task!r}")
    if (re.search(r"--set crucible_project_key", task)
            or not _KEY_NOT_MIRRORED.search(task)):
        out.append(f"the task does not leave CRUCIBLE_PROJECT_KEY unmirrored: {task!r}")
    # MIGRATED at CR-MDB-082 (§S5.5, R7): MODELB_VERSION is left out of the mirror too.
    if (re.search(r"--set modelb_version", task)
            or not _VERSION_NOT_MIRRORED.search(task)):
        out.append(f"the task does not leave MODELB_VERSION unmirrored: {task!r}")
    if not (re.search(r"\bre-?run\b", task)
            and re.search(r"\.env\b.{0,40}\bchang|\bchang\w*.{0,20}\.env\b", task)):
        out.append(f"the task is not re-run whenever .env changes: {task!r}")
    if "<label>" in task:
        out.append("the task names the <label> placeholder, not the project's label")
    if re.search(r"--agent " + re.escape(literal) + r"(?![\w-])", task):
        out.append(f"the task carries the literal name {literal!r}, not {ORCHESTRATOR_REF}")
    if crucible_absent:
        anchor = register if register in task else "project-meta"
        out += _remediation_first(task, _remediation("crucible"), anchor,
                                  "Crucible (project-meta)")
    return out


def setup_task_findings(body: str, *, today: str, multi: bool, project: str,
                        crucible_absent: bool = False, sandesh_absent: bool = False,
                        token: str = _verdicts.TOKEN) -> list[str]:
    """What the Setup section ``body`` lacks of the README's setup tasks (CR-MDB-048 §S2): the
    dated scaffold line; one Crucible registration task naming ``CRUCIBLE_PROJECT_KEY`` in
    ``.env`` (its remediation first when Crucible is absent, none when present); one
    ``REPO_OWNER`` check; in multi mode one Sandesh task naming the Mainline address, direnv and
    its hook, ``direnv allow`` per ``.envrc`` and the Track launch line (its remediation first
    when Sandesh is absent); in solo mode no Sandesh/direnv task.

    MIGRATED at CR-MDB-118 (§S1.2, ruling 5): the direnv task — install direnv, ``direnv
    allow`` — is carried in EVERY mode, solo too, wherever in the section; solo still has no
    Sandesh task. The multi Sandesh task's Track launch line sets both
    ``WORKFLOW_ORCHESTRATOR=track<N>-<token>`` and ``SANDESH_ADDRESS="Track <N> - <Project>"``
    (``token`` the project's token or a placeholder); its sentence is not pinned."""
    out: list[str] = []
    direnv_missing = [what for what, rx in (
        ("installing direnv", r"\binstall\w*\b.*\bdirenv\b"), ("direnv allow", r"direnv allow"))
        if not units_with(body, rx)]
    if direnv_missing:
        out.append(f"no direnv task: the Setup section does not name {', '.join(direnv_missing)}")
    if not units_with(body, r"modelb-axi init", re.escape(today)):
        out.append(f"no dated scaffold line ({today}, modelb-axi init)")
    crucible = _registration_tasks(body)
    if len(crucible) != 1:
        out.append(f"want one Crucible registration task, found {len(crucible)}")
    else:
        task = crucible[0]
        if not re.search(r"\.env(?!\.local)\b", task) or ".env.local" in task:
            out.append(f"the registration task does not name .env for the key: {task!r}")
        if crucible_absent:
            out += _remediation_first(task, _remediation("crucible"), "crucible_project_key",
                                      "Crucible")
    if not crucible_absent and normalise(_remediation("crucible")) in normalise(body):
        out.append("a present Crucible's remediation is named")
    if len(units_with(body, r"\brepo_owner\b", r"\bowner\b")) != 1:
        out.append("want one REPO_OWNER check")
    mainline = f"mainline - {project.lower()}"
    sandesh = units_with(body, re.escape(mainline))
    if multi:
        if len(sandesh) != 1:
            out.append(f"want one Sandesh task naming {mainline!r}, found {len(sandesh)}")
        else:
            task = sandesh[0]
            # MIGRATED at CR-MDB-118 (§S1.2): the direnv steps are checked section-wide, in
            # every mode, above; the Track launch sets the Track's orchestrator beside its
            # address (was the literal `env SANDESH_ADDRESS="Track <N> - <P>" pi`).
            checks = (
                ("the Track launch's orchestrator",
                 r"\bworkflow_orchestrator=track<n>-(?:<token>|<project_token>|"
                 + re.escape(token.lower()) + r")(?![\w-])"),
                ("the Track launch's address",
                 r'\bsandesh_address="track <n> - (?:<project>|' + re.escape(project.lower())
                 + r')"'),
            )
            out += [f"the Sandesh task does not name {what}: {task!r}"
                    for what, rx in checks if not re.search(rx, task)]
            if sandesh_absent:
                out += _remediation_first(task, _remediation("sandesh"), mainline, "Sandesh")
    else:
        # MIGRATED at CR-MDB-118 (§S1.2): a solo Setup section carries the direnv task, and
        # still no Sandesh task.
        if sandesh:
            out.append("a solo project's Setup section carries a Sandesh task")
    if not sandesh_absent and normalise(_remediation("sandesh")) in normalise(body):
        out.append("a present Sandesh's remediation is named")
    return out


def header_line_findings(text: str) -> list[str]:
    """What the root ``AGENTS.md`` lacks of the README's header slots (CR-MDB-048 §S2): one
    Design contract and one Evidence base fill-in line, one Ontology line citing
    ``~/.agents/skills/model-b/SKILL.md`` without a ``crucible:`` prefix; no target release."""
    out: list[str] = []
    for slot in ("design contract", "evidence base"):
        found = units_with(text, r"\b" + slot + r"\b")
        if len(found) != 1:
            out.append(f"want one {slot} line, found {len(found)}")
        elif not re.search(r"\b" + slot + r"\b.{0,12}fill in", found[0]):
            out.append(f"the {slot} line is not a fill-in line: {found[0]!r}")
    ontology = units_with(text, r"\bontology\b")
    if len(ontology) != 1:
        out.append(f"want one ontology line, found {len(ontology)}")
    elif (normalise(ONTOLOGY_PATH) not in ontology[0]) or "crucible:" in ontology[0]:
        out.append(f"the ontology line does not cite {ONTOLOGY_PATH} unprefixed: {ontology[0]!r}")
    if units_with(text, r"\btarget release\b"):
        out.append("a target release is scaffolded")
    return out


def workflow_rules_findings(rules: str) -> list[str]:
    """What the Workflow rules section ``rules`` lacks (CR-MDB-048 §S2): the Crucible board holds
    the queue and the execution state; ``docs/changes/`` holds the specs; the registration rule
    points to the Setup section; and no README is named.

    MIGRATED at CR-MDB-106 (§S3.5, AC5/AC6; was "the manual registrations point to the Setup
    section"): the registration rule names ``init --register`` and the Setup section in one
    bullet, and no rule says registrations are manual in scaffold v1."""
    out: list[str] = []
    if not units_with(rules, r"\bcrucible\b", r"\bboard\b", r"\bqueue\b",
                           r"\bexecution state\b"):
        out.append("no rule says the Crucible board holds the queue and the execution state")
    if not units_with(rules, r"docs/changes/?", r"\bspecs?\b"):
        out.append("no rule says docs/changes/ holds the specs")
    if not units_with(rules, r"(?<![\w-])init --register(?![\w-])", SETUP_SECTION_RE.pattern):
        out.append("no rule names `init --register` and the Setup section")
    retired = [u for u in norm_units(rules) if retired_registration_words(u)]
    if retired:
        out.append(f"a rule still says registrations are manual: {retired[0]!r}")
    named = units_with(rules, r"\breadme\b")
    if named:
        out.append(f"a rule names a README: {named[0]!r}")
    return out


# ------------------------------------------------------------------ sandbox ----

class _Case(_verdicts._InitSandboxCase):
    """The CR-MDB-045 init sandbox; every tool recorded present unless a test says otherwise."""

    def setUp(self):
        super().setUp()
        self.write_install(_verdicts._complete_verdicts("detected"))
        self.target = self.root / "proj"
        self.today = datetime.date.today().isoformat()

    def install_with(self, **states) -> None:
        verdicts = _verdicts._complete_verdicts("detected")
        verdicts.update(states)
        self.write_install(verdicts)

    def init_ok(self, **fields) -> tuple[dict, str]:
        rc, axi, err = self.run_init(self.target, **fields)
        self.assertEqual((rc, axi.get("ok")), (0, True), f"init must succeed; stderr={err!r}")
        return axi, err

    def text(self, rel: str) -> str:
        path = self.target / rel
        self.assertTrue(path.is_file(), f"{rel} was not emitted")
        return path.read_text(encoding="utf-8")

    def on_disk(self) -> set:
        return {p.relative_to(self.target).as_posix() for p in self.target.rglob("*")
                if p.is_file() and ".git" not in p.relative_to(self.target).parts}


SHAPES = (("solo", "standalone"), ("solo", MONOREPO), (MULTI, "standalone"), (MULTI, MONOREPO))


# ------------------------------------------------------------------ docs/changes/ ----

class ScaffoldDocsChangesTest(_Case):
    """AC — ``init`` writes no ``docs/changes/README.md`` and writes ``docs/changes/.gitkeep``;
    ``planned`` lists ``.gitkeep`` and not the README; ``emitted`` matches the files on disk."""

    def test_plan_files_lists_the_gitkeep_and_not_the_readme(self):
        for subs in ([], [str(s) for s in SUBS]):
            with self.subTest(subs=subs):
                plan = scaffold.plan_files(subs)
                self.assertEqual(plan.count(GITKEEP), 1, plan)
                self.assertNotIn(README, plan)
                self.assertEqual(plan.count("docs/research/.gitkeep"), 1,
                                 "the research placeholder stays")

    def test_every_shape_writes_the_gitkeep_and_no_readme(self):
        for mode, shape in SHAPES:
            with self.subTest(mode=mode, shape=shape):
                self.target = self.root / f"proj-{mode.replace(':', '')}-{shape.split(':')[0]}"
                axi, _err = self.init_ok(mode=mode, repo_shape=shape)
                self.assertFalse((self.target / README).exists(), "no queue README is written")
                self.assertTrue((self.target / GITKEEP).is_file(), f"{GITKEEP} is written")
                self.assertEqual((self.target / GITKEEP).read_bytes(), b"", "an empty .gitkeep")
                self.assertEqual(sorted(p.name for p in (self.target / "docs/changes").iterdir()),
                                 [".gitkeep"], "docs/changes/ holds the .gitkeep alone")
                planned, emitted = axi.get("planned", []), axi.get("emitted", [])
                self.assertEqual((planned.count(GITKEEP), emitted.count(GITKEEP)), (1, 1),
                                 f"planned={planned!r}")
                self.assertNotIn(README, planned)
                self.assertNotIn(README, emitted)
                for sub in (SUBS if shape == MONOREPO else ()):
                    self.assertFalse((self.target / sub / README).exists(),
                                     f"no README under {sub}/ either")

    def test_emitted_matches_the_files_on_disk(self):
        axi, _err = self.init_ok(mode=MULTI, repo_shape=MONOREPO)
        emitted = axi.get("emitted", [])
        self.assertEqual(len(emitted), len(set(emitted)), "each file emitted once")
        self.assertEqual(set(emitted), self.on_disk())

    def test_a_mid_emission_failure_reports_exactly_the_files_on_disk_and_no_readme(self):
        with mock.patch.object(scaffold, "_render_agents_md",
                               side_effect=OSError("injected mid-emission failure")):
            rc, axi, err = self.run_init(self.target)
        self.assertEqual((rc, axi.get("ok")), (3, False), f"stderr={err!r}")
        on_disk = self.on_disk()
        self.assertTrue(on_disk, "the failure lands after some files are written")
        self.assertEqual(set(axi.get("emitted") or []), on_disk, "CR-MDB-033: emitted is on disk")
        self.assertNotIn(README, on_disk)

    def test_dry_run_plans_the_gitkeep_and_writes_nothing(self):
        axi, _err = self.init_ok(mode=MULTI, repo_shape=MONOREPO, dry_run=True)
        planned = axi.get("planned", [])
        self.assertEqual(planned.count(GITKEEP), 1, planned)
        self.assertNotIn(README, planned)
        self.assertEqual(axi.get("emitted"), [], "a dry run emits nothing")
        self.assertFalse(self.target.exists(), "--dry-run writes nothing")

    def test_the_scaffold_commit_carries_the_gitkeep_and_no_readme(self):
        self.init_ok(no_commit=False)
        tracked = subprocess.run(["git", "-C", str(self.target), "ls-files"], capture_output=True,
                                 text=True, timeout=30, check=True).stdout.splitlines()
        self.assertIn(GITKEEP, tracked)
        self.assertNotIn(README, tracked)


# ------------------------------------------------------------------ the Setup section ----

class RootSetupSectionTest(_Case):
    """AC — the root ``AGENTS.md`` has ONE ``## Setup`` section carrying every setup task the
    README carried, with the same absent-tool remediations and the multi-mode Sandesh/direnv
    task; no sub-project ``AGENTS.md`` has one."""

    def setup_of(self, **fields) -> str:
        self.init_ok(**fields)
        agents_md = self.text("AGENTS.md")
        self.assertEqual(setup_heading_count(agents_md), 1,
                         f"one ## Setup section in the root AGENTS.md; AGENTS.md={agents_md!r}")
        return setup_body(agents_md)

    def test_solo_carries_the_scaffold_line_registration_and_owner_check(self):
        body = self.setup_of()
        self.assertEqual(setup_task_findings(body, today=self.today, multi=False,
                                             project=PROJECT), [], body)

    def test_multi_also_carries_the_sandesh_and_direnv_task(self):
        body = self.setup_of(mode=MULTI)
        self.assertEqual(setup_task_findings(body, today=self.today, multi=True,
                                             project=PROJECT), [], body)

    def test_multi_sandesh_task_names_the_sandesh_project_override(self):
        body = self.setup_of(mode=MULTI, sandesh_project="Foo_Bar")
        self.assertEqual(setup_task_findings(body, today=self.today, multi=True,
                                             project="Foo_Bar"), [], body)

    def test_an_absent_crucible_puts_its_remediation_first(self):
        self.install_with(crucible="absent")
        body = self.setup_of()
        self.assertEqual(setup_task_findings(body, today=self.today, multi=False, project=PROJECT,
                                             crucible_absent=True), [], body)

    def test_an_absent_sandesh_puts_its_remediation_first_in_multi_mode(self):
        self.install_with(sandesh="absent")
        body = self.setup_of(mode=MULTI)
        self.assertEqual(setup_task_findings(body, today=self.today, multi=True, project=PROJECT,
                                             sandesh_absent=True), [], body)

    def test_the_monorepo_root_has_the_section_and_no_sub_project_has_one(self):
        body = self.setup_of(mode=MULTI, repo_shape=MONOREPO)
        self.assertEqual(setup_task_findings(body, today=self.today, multi=True,
                                             project=PROJECT), [], body)
        for sub in SUBS:
            with self.subTest(sub=sub):
                text = self.text(f"{sub}/AGENTS.md")
                self.assertEqual(setup_heading_count(text), 0, text)
                self.assertNotIn("CRUCIBLE_PROJECT_KEY", text, "no setup task in a sub-project")


class RootSetupProjectMetaTaskTest(_Case):
    """CR-MDB-057 §S3/AC — the Setup section ``init`` writes carries the ``project-meta`` task
    directly after the Crucible registration task (before the Sandesh task in multi mode):
    register the orchestrator under the project's real label, mirror the root ``.env``'s keys
    but ``CRUCIBLE_PROJECT_KEY`` with ``project-meta --set … --agent <label>``, re-run on any
    ``.env`` change; the Crucible remediation first when Crucible is absent; and
    ``setup_task_findings`` still finds exactly one registration task."""

    def setup_of(self, **fields) -> str:
        self.init_ok(**fields)
        return setup_body(self.text("AGENTS.md"))

    def test_solo_carries_the_task_after_the_registration_under_the_solo_label(self):
        body = self.setup_of()
        self.assertEqual(project_meta_task_findings(body, label=SOLO_LABEL, multi=False,
                                                    project=PROJECT), [], body)
        self.assertEqual(setup_task_findings(body, today=self.today, multi=False,
                                             project=PROJECT), [], body)

    def test_multi_carries_the_task_before_the_sandesh_task_under_the_mainline_label(self):
        body = self.setup_of(mode=MULTI)
        self.assertEqual(project_meta_task_findings(body, label=MULTI_LABEL, multi=True,
                                                    project=PROJECT), [], body)
        self.assertEqual(setup_task_findings(body, today=self.today, multi=True,
                                             project=PROJECT), [], body)

    def test_an_absent_crucible_puts_its_remediation_first_in_the_task(self):
        self.install_with(crucible="absent")
        body = self.setup_of()
        self.assertEqual(project_meta_task_findings(body, label=SOLO_LABEL, multi=False,
                                                    project=PROJECT, crucible_absent=True),
                         [], body)
        self.assertEqual(setup_task_findings(body, today=self.today, multi=False, project=PROJECT,
                                             crucible_absent=True), [], body)

    def test_the_monorepo_root_carries_the_task_and_no_sub_project_does(self):
        body = self.setup_of(mode=MULTI, repo_shape=MONOREPO)
        self.assertEqual(project_meta_task_findings(body, label=MULTI_LABEL, multi=True,
                                                    project=PROJECT), [], body)
        for sub in SUBS:
            with self.subTest(sub=sub):
                self.assertNotIn("project-meta", self.text(f"{sub}/AGENTS.md"))


# ------------------------------------------------------------------ the python task ----

# REMOVED at CR-MDB-117 (§S1.1): python_interpreter_task(), the task's exact line — its note
# is prose (PRD D6 2026-12-06); the task is now found by its lead and its commands.

#: CR-MDB-117 §S1.1: the package the Crucible 0.5.0 python client no longer needs.
RETIRED_PACKAGE = "unittest-xml-reporting"

#: The task's lead, as §S4 words it — what a project without the python stack never carries.
PYTHON_TASK_LEAD = "Create the python test interpreter"


class RootSetupPythonInterpreterTaskTest(_Case):
    """CR-MDB-063 §S4/AC, through the real ``run_init`` in the CR-MDB-045 sandbox: when the
    project's stacks include ``python``, the ``## Setup`` section carries ONE unchecked task —
    led by §S4's lead, its commands the requirements route data — after the ``project-meta``
    task and the Sandesh task (when present), before the ``REPO_OWNER`` check. A project
    without the python stack carries no such task."""

    def setup_tasks(self, **fields) -> list[str]:
        """The Setup section's task lines (``- [``) of an ``init`` run with ``fields``."""
        self.init_ok(**fields)
        body = setup_body(self.text("AGENTS.md"))
        self.assertTrue(body, "the root AGENTS.md carries a ## Setup section")
        return [ln for ln in body.splitlines() if ln.startswith("- [")]

    def index_of(self, tasks: list[str], needle: str, what: str) -> int:
        hits = [i for i, ln in enumerate(tasks) if needle in ln]
        self.assertEqual(len(hits), 1, f"fixture: one {what} task; tasks={tasks!r}")
        return hits[0]

    def assert_placed_task(self, tasks: list[str], *, multi: bool) -> None:
        # MIGRATED at CR-MDB-117 (§S1.1): one unchecked task led by PYTHON_TASK_LEAD, its
        # placement pinned — no longer its exact line.
        hits = [i for i, ln in enumerate(tasks) if PYTHON_TASK_LEAD in ln]
        self.assertEqual(len(hits), 1,
                         f"§S4: exactly one python interpreter task; tasks={tasks!r}")
        self.assertTrue(tasks[hits[0]].startswith(f"- [ ] {PYTHON_TASK_LEAD}"),
                        f"§S4: an unchecked task; task={tasks[hits[0]]!r}")
        at = hits[0]
        meta = self.index_of(tasks, "project-meta", "project-meta")
        owner = self.index_of(tasks, "REPO_OWNER", "REPO_OWNER")
        self.assertLess(meta, at, f"§S4: after the project-meta task; tasks={tasks!r}")
        self.assertLess(at, owner, f"§S4: before the REPO_OWNER check; tasks={tasks!r}")
        if multi:
            sandesh = self.index_of(tasks, f"Mainline - {PROJECT}", "Sandesh")
            self.assertLess(sandesh, at, f"§S4: after the Sandesh task; tasks={tasks!r}")

    def test_a_solo_python_project_carries_the_task_after_project_meta_before_the_owner_check(self):
        self.assert_placed_task(self.setup_tasks(stacks="python"), multi=False)

    def test_a_multi_python_project_carries_the_task_after_the_sandesh_task(self):
        self.assert_placed_task(self.setup_tasks(stacks="python", mode=MULTI), multi=True)

    def test_a_selection_including_python_carries_the_task(self):
        self.assert_placed_task(self.setup_tasks(stacks="python,rust"), multi=False)

    def test_a_multi_selection_with_python_second_carries_the_task(self):
        self.assert_placed_task(self.setup_tasks(stacks="rust,python", mode=MULTI), multi=True)

    def test_the_task_commands_are_the_requirements_route_data(self):
        tasks = self.setup_tasks(stacks="python")
        hits = [ln for ln in tasks if PYTHON_TASK_LEAD in ln]
        self.assertEqual(len(hits), 1, f"§S4: one python interpreter task; tasks={tasks!r}")
        commands = re.findall(r"`([^`]+)`", hits[0].split(" — ", 1)[0])
        self.assertEqual(tuple(commands), tuple(requirements_data.PYTHON_VENV_ROUTE),
                         f"§S4: the task's commands are §S2's route data, in order; "
                         f"task={hits[0]!r}")

    def test_the_python_task_installs_coverage_and_not_unittest_xml_reporting(self):
        # CR-MDB-117 AC1 (§S1.1): the Setup task names `uv pip install coverage`, and the
        # Setup section names unittest-xml-reporting nowhere.
        self.init_ok(stacks="python")
        body = setup_body(self.text("AGENTS.md"))
        tasks = [ln for ln in body.splitlines() if PYTHON_TASK_LEAD in ln]
        self.assertEqual(len(tasks), 1, f"one python interpreter task; Setup={body!r}")
        self.assertIn("`uv pip install coverage`", tasks[0], f"task={tasks[0]!r}")
        self.assertNotIn(RETIRED_PACKAGE, body, f"Setup={body!r}")

    def test_a_rust_project_carries_no_python_interpreter_task(self):
        for mode in ("solo", MULTI):
            with self.subTest(mode=mode):
                self.target = self.root / f"proj-rust-{mode.replace(':', '')}"
                self.init_ok(stacks="rust", mode=mode)
                body = setup_body(self.text("AGENTS.md"))
                self.assertTrue(body, "the root AGENTS.md carries a ## Setup section")
                self.assertNotIn(PYTHON_TASK_LEAD, body, f"§S4: no python task; Setup={body!r}")
                for command in requirements_data.PYTHON_VENV_ROUTE:
                    self.assertNotIn(command, body,
                                     f"§S4: a rust project's Setup names no route command; "
                                     f"Setup={body!r}")
                # The rest of the section is untouched: the owner check is still the last task.
                tasks = [ln for ln in body.splitlines() if ln.startswith("- [")]
                self.assertIn("REPO_OWNER", tasks[-1], f"tasks={tasks!r}")


# ------------------------------------------------------------------ the git flow task ----

#: CR-MDB-100 §S5.3: the command the task runs, and the step its --no-commit variant adds.
GIT_FLOW_INIT = "`git flow init -d`"
GIT_BRANCH_MASTER = "`git branch master`"


class RootSetupGitFlowTaskTest(_Case):
    """CR-MDB-100 §S5.3 (AC4): when ``init`` has not run ``git flow init -d`` itself, the Setup
    section carries ONE git flow task, directly after the direnv task and before the Sandesh
    task (multi mode):

    - git-flow recorded present and ``--no-commit``: run ``git flow init -d`` before the first
      commit, with ``git branch master`` first when already committed; no install step;
    - git-flow recorded absent or unrecorded: the row's remediation, then ``git flow init -d``;
      under ``--no-commit`` with the ``git branch master`` step too.

    With git-flow recorded present and a commit, ``init`` ran it (the sandbox's stand-in
    ``git-flow``, :class:`tests.test_init_tool_verdicts._InitSandboxCase`) and there is no task.
    An unrecorded git-flow is also listed in the capability contract as ``unknown`` with its
    remediation (§S5.1)."""

    def tasks(self) -> list[str]:
        body = setup_body(self.text("AGENTS.md"))
        self.assertTrue(body, "the root AGENTS.md carries a ## Setup section")
        return [ln for ln in body.splitlines() if ln.startswith("- [")]

    def git_flow_task(self, tasks: list[str], *, multi: bool) -> str:
        """The one git flow task, checked to sit right after the direnv task and, in multi
        mode, right before the Sandesh task."""
        found = [i for i, ln in enumerate(tasks) if GIT_FLOW_INIT in ln]
        self.assertEqual(len(found), 1, f"§S5.3: one git flow task; tasks={tasks!r}")
        direnv = [i for i, ln in enumerate(tasks) if "direnv allow" in ln]
        self.assertEqual(len(direnv), 1, f"precondition: one direnv task; tasks={tasks!r}")
        self.assertEqual(found[0], direnv[0] + 1,
                         f"§S5.3: directly after the direnv task; tasks={tasks!r}")
        sandesh = [i for i, ln in enumerate(tasks) if f"Mainline - {PROJECT}" in ln]
        if multi:
            self.assertEqual(sandesh, [found[0] + 1],
                             f"§S5.3: directly before the Sandesh task; tasks={tasks!r}")
        else:
            self.assertEqual(sandesh, [], "precondition: no Sandesh task in solo mode")
        return tasks[found[0]]

    def install_git_flow(self, verdict: str | None) -> None:
        verdicts = _verdicts._complete_verdicts("detected")
        if verdict is None:
            verdicts.pop(GIT_FLOW_ID, None)
        else:
            verdicts[GIT_FLOW_ID] = verdict
        self.write_install(verdicts)

    def test_recorded_present_with_a_commit_runs_it_and_carries_no_task(self):
        self.install_git_flow("detected")
        self.init_ok(no_commit=False)
        self.assertEqual([c["args"] for c in git_flow_calls(self.git_flow_log)], ["init -d"],
                         "§S5.2: init ran `git flow init -d` itself")
        tasks = self.tasks()
        self.assertEqual([ln for ln in tasks if "git flow" in ln], [],
                         f"§S5.3: no git flow task when init ran it; tasks={tasks!r}")

    def test_recorded_present_with_no_commit_says_to_run_it_before_the_first_commit(self):
        remediation = requirement_row(GIT_FLOW_ID)["remediation"]
        for mode in ("solo", MULTI):
            with self.subTest(mode=mode):
                self.target = self.root / f"proj-present-{mode.replace(':', '')}"
                self.install_git_flow("detected")
                self.init_ok(mode=mode, no_commit=True)
                task = self.git_flow_task(self.tasks(), multi=mode != "solo")
                self.assertIn(GIT_BRANCH_MASTER, task,
                              f"§S5.3: `git branch master` first if already committed; {task!r}")
                self.assertNotIn(remediation, task, f"§S5.3: git-flow is present; {task!r}")
                self.assertEqual(git_flow_calls(self.git_flow_log), [])

    def test_recorded_absent_or_unrecorded_says_to_install_it_then_run_it(self):
        remediation = requirement_row(GIT_FLOW_ID)["remediation"]
        for verdict in ("absent", None):
            for mode in ("solo", MULTI):
                for no_commit in (False, True):
                    with self.subTest(verdict=verdict or "unrecorded", mode=mode,
                                      no_commit=no_commit):
                        self.target = self.root / (
                            f"proj-{verdict or 'unrecorded'}-{mode.replace(':', '')}-{no_commit}")
                        self.install_git_flow(verdict)
                        self.init_ok(mode=mode, no_commit=no_commit)
                        task = self.git_flow_task(self.tasks(), multi=mode != "solo")
                        self.assertIn(remediation, task, f"§S5.3: install it; {task!r}")
                        self.assertLess(task.index(remediation), task.index(GIT_FLOW_INIT),
                                        f"§S5.3: install, then init; {task!r}")
                        if no_commit:
                            self.assertIn(GIT_BRANCH_MASTER, task,
                                          f"§S5.3: under --no-commit, both steps; {task!r}")
                        else:
                            self.assertNotIn(GIT_BRANCH_MASTER, task,
                                             f"§S5.3: init made its commit on master; {task!r}")
        self.assertEqual(git_flow_calls(self.git_flow_log), [],
                         "§S5.2: init runs git flow only when it is recorded present")

    def test_an_unrecorded_git_flow_is_an_unknown_capability_contract_line(self):
        self.install_git_flow(None)
        self.init_ok()
        remediation = requirement_row(GIT_FLOW_ID)["remediation"]
        contract = md_section(self.text("AGENTS.md"), "## Harness capability contract")
        self.assertTrue(contract, "precondition: the capability contract is rendered")
        lines = [ln for ln in contract.splitlines() if ln.startswith(f"- `{GIT_FLOW_ID}`")]
        self.assertEqual(lines, [f"- `{GIT_FLOW_ID}` (recommended): unknown — {remediation}"],
                         f"§S5.1: one line, as for gh; contract={contract!r}")


# ------------------------------------------------------------------ the arduino keys task ----

#: CR-MDB-084 §S4.1: an arduino project's Setup task, byte for byte (the spec's ```text block).
ARDUINO_KEYS_TASK = (
    "- [ ] Set the arduino client's keys in the root `.env`: `ARDUINO_FQBN`, the board's FQBN "
    "(`arduino-cli board listall` prints them), and `ARDUINO_CLI`, the `arduino-cli` command "
    "(`arduino-cli` when it is on `PATH`); when the firmware is not at the root, also "
    "`ARDUINO_CRUCIBLE_PROJECT_DIR`, the firmware's directory relative to the root, which must be "
    "a declared sub-project holding its own `.env`; restart Pi after changing `.env`"
)
#: CR-MDB-084 §S4.2: what no line of a project without the arduino stack names.
ARDUINO_KEY_PREFIX = "ARDUINO_"


class RootSetupArduinoKeysTaskTest(_Case):
    """CR-MDB-084 §S4/AC2, through the real ``run_init`` in the CR-MDB-045 sandbox: an arduino
    project's ``## Setup`` section carries exactly the §S4.1 line once, directly after the direnv
    task and directly before the git flow task (when ``init`` has not run git flow itself); a
    project without the arduino stack carries no line naming an ``ARDUINO_`` key."""

    def tasks_of(self, **fields) -> list[str]:
        self.init_ok(**fields)
        body = setup_body(self.text("AGENTS.md"))
        self.assertTrue(body, "the root AGENTS.md carries a ## Setup section")
        return [ln for ln in body.splitlines() if ln.startswith("- [")]

    def direnv_index(self, tasks: list[str]) -> int:
        direnv = [i for i, ln in enumerate(tasks) if "direnv allow" in ln]
        self.assertEqual(len(direnv), 1, f"precondition: one direnv task; tasks={tasks!r}")
        return direnv[0]

    def test_an_arduino_project_carries_the_task_between_the_direnv_and_git_flow_tasks(self):
        # git-flow unrecorded, so init does not run it and the Setup section carries its task.
        for stacks in ("arduino", "python,arduino"):
            for mode in ("solo", MULTI):
                with self.subTest(stacks=stacks, mode=mode):
                    self.target = self.root / f"proj-{stacks.replace(',', '-')}-{mode.replace(':', '')}"
                    verdicts = _verdicts._complete_verdicts("detected")
                    verdicts.pop(GIT_FLOW_ID, None)
                    self.write_install(verdicts)
                    tasks = self.tasks_of(stacks=stacks, mode=mode)
                    at = self.direnv_index(tasks) + 1
                    self.assertLess(at, len(tasks), f"§S4.1: a task follows direnv; {tasks!r}")
                    self.assertEqual(tasks[at], ARDUINO_KEYS_TASK,
                                     f"§S4.1: directly after the direnv task; tasks={tasks!r}")
                    self.assertIn(GIT_FLOW_INIT, tasks[at + 1],
                                  f"§S4.1: directly before the git flow task; tasks={tasks!r}")
                    self.assertEqual(tasks.count(ARDUINO_KEYS_TASK), 1,
                                     f"§S4.1: exactly once; tasks={tasks!r}")

    def test_with_init_running_git_flow_the_task_still_follows_the_direnv_task(self):
        self.write_install(_verdicts._complete_verdicts("detected"))
        tasks = self.tasks_of(stacks="arduino", no_commit=False)
        self.assertEqual([ln for ln in tasks if "git flow" in ln], [],
                         f"precondition: init ran git flow, so no git flow task; tasks={tasks!r}")
        self.assertEqual(tasks[self.direnv_index(tasks) + 1], ARDUINO_KEYS_TASK,
                         f"§S4.1: directly after the direnv task; tasks={tasks!r}")

    def test_the_task_is_one_whole_line_of_agents_md(self):
        self.init_ok(stacks="arduino")
        lines = self.text("AGENTS.md").splitlines()
        self.assertEqual(lines.count(ARDUINO_KEYS_TASK), 1,
                         "§S4.1: the task is written byte for byte, as one line")

    def test_a_project_without_the_arduino_stack_carries_no_arduino_key_line(self):
        for stacks in ("python", "rust"):
            with self.subTest(stacks=stacks):
                self.target = self.root / f"proj-{stacks}"
                self.init_ok(stacks=stacks)
                agents_md = self.text("AGENTS.md")
                self.assertIn("direnv allow", setup_body(agents_md),
                              "precondition: the Setup section carries the direnv task")
                self.assertEqual(
                    [ln for ln in agents_md.splitlines() if ARDUINO_KEY_PREFIX in ln], [],
                    f"§S4.2: a {stacks} project's AGENTS.md names no {ARDUINO_KEY_PREFIX} key",
                )


# ------------------------------------------------------------------ header lines ----

class RootHeaderLinesTest(_Case):
    """AC — the root ``AGENTS.md`` carries Design contract, Evidence base and Ontology lines, the
    Ontology citing ``~/.agents/skills/model-b/SKILL.md``; no target release, no queue table."""

    def test_the_header_slots_are_lines_of_the_root_agents_md(self):
        for mode, shape in ((("solo", "standalone"), (MULTI, MONOREPO))):
            with self.subTest(mode=mode, shape=shape):
                self.target = self.root / f"proj-{mode.replace(':', '')}"
                self.init_ok(mode=mode, repo_shape=shape)
                text = self.text("AGENTS.md")
                self.assertEqual(header_line_findings(text), [], text)
                self.assertNotIn("| CR | Title | Wave | Depends on |", text, "no queue table")


# ------------------------------------------------------------------ Workflow rules ----

class RootWorkflowRulesTest(_Case):
    """AC — the Workflow rules name the board and the Setup section, not the README."""

    def test_the_workflow_rules_name_the_board_the_specs_and_the_setup_section(self):
        self.init_ok(mode=MULTI)
        rules = md_section(self.text("AGENTS.md"), "## Workflow rules")
        self.assertTrue(rules, "the Workflow rules section stays")
        self.assertEqual(workflow_rules_findings(rules), [], rules)

    def test_the_root_agents_md_names_no_readme_as_the_queue_or_setup(self):
        self.init_ok(mode=MULTI, repo_shape=MONOREPO)
        for rel in ("AGENTS.md", *(f"{s}/AGENTS.md" for s in SUBS)):
            with self.subTest(file=rel):
                named = [u for u in norm_units(self.text(rel))
                         if "docs/changes/readme" in u or re.search(r"\bqueue readme\b", u)]
                self.assertEqual(named, [])


# ------------------------------------------------------------------ readers ----

class SetupReadersTest(_Case):
    """AC — ``init``'s stderr note, ``setup_required``'s note and ``project_schema.toml`` name the
    Setup section, not the README; ``setup_required`` keeps its shape and keys."""

    def test_the_stderr_note_after_a_write_names_the_routes_and_the_setup_section(self):
        # MIGRATED at CR-MDB-106 (§S3.2, AC5/AC6; was
        # test_the_stderr_note_after_a_write_names_the_setup_section, which counted the
        # "registrations are manual" note): not registered, init gives one note naming
        # `init --register` and `project-create … --write-env`, AGENTS.md and its Setup section;
        # no stderr line says registrations are manual in scaffold v1.
        _axi, err = self.init_ok()
        notes = [ln for ln in err.splitlines()
                 if re.search(r"(?<![\w-])init --register(?![\w-])", normalise(ln))
                 and "setup required" not in ln]
        self.assertEqual(len(notes), 1, f"one registration note; stderr={err!r}")
        self.assertEqual(registration_route_findings(notes[0]), [], notes[0])
        self.assertIn("AGENTS.md", notes[0])
        self.assertRegex(normalise(notes[0]), SETUP_SECTION_RE)
        self.assertEqual(retired_registration_words(err), [], f"stderr={err!r}")
        self.assertNotRegex(err, r"docs/changes/README|(?i:queue README)", "stderr names no README")

    def test_setup_required_keeps_its_shape_and_its_note_names_the_setup_section(self):
        for dry_run in (False, True):
            with self.subTest(dry_run=dry_run):
                self.target = self.root / f"proj-{dry_run}"
                axi, err = self.init_ok(dry_run=dry_run)
                rows = axi.get("setup_required")
                if not isinstance(rows, list):
                    self.fail(f"setup_required is a list; axi={axi!r}")
                self.assertEqual([sorted(r) for r in rows], [["file", "key", "note"]], rows)
                row = rows[0]
                self.assertEqual((row["key"], row["file"]), ("CRUCIBLE_PROJECT_KEY", ".env"))
                note = row["note"]
                for word in ("Crucible", "regist", ".env", "AGENTS.md"):
                    self.assertIn(word, note, f"the note names {word!r}: {note!r}")
                self.assertRegex(normalise(note), SETUP_SECTION_RE)
                self.assertNotIn("README", note)
                # CR-MDB-106 §S3.2 (AC5): the note, fed by the schema's step, names the routes.
                self.assertEqual(registration_route_findings(note), [], note)
                lines = [ln for ln in err.splitlines() if "setup required" in ln]
                self.assertEqual(len(lines), 1, err)
                self.assertRegex(normalise(lines[0]), SETUP_SECTION_RE)

    def test_the_schema_entries_that_named_the_readme_name_the_setup_section(self):
        entries = {e["name"]: e for e in scaffold.load_schema(SCHEMA_PATH)}
        for name, field in README_NAMING_ENTRIES:
            with self.subTest(key=name, field=field):
                value = entries[name][field]
                text = " ".join(value) if isinstance(value, list) else value
                self.assertIn("AGENTS.md", text)
                self.assertRegex(normalise(text), SETUP_SECTION_RE)
        for entry in entries.values():
            for field in ("readers", "step"):
                value = entry.get(field) or ""
                text = " ".join(value) if isinstance(value, list) else value
                with self.subTest(key=entry["name"], field=field):
                    self.assertNotRegex(text, r"(?i)\breadme\b")

    def test_the_crucible_project_key_step_names_the_registration_routes(self):
        """CR-MDB-106 §S3.2 (AC5): ``project_schema.toml``'s ``CRUCIBLE_PROJECT_KEY`` step names
        ``init --register`` and ``project-create … --write-env``, and is no longer "manual in
        scaffold v1"."""
        entries = {e["name"]: e for e in scaffold.load_schema(SCHEMA_PATH)}
        step = entries["CRUCIBLE_PROJECT_KEY"]["step"]
        self.assertEqual(registration_route_findings(step), [], step)


# ------------------------------------------------------------------ registration words ----

def sandesh_task_findings(task: str) -> list[str]:
    """What the multi-mode Sandesh task ``task`` lacks of CR-MDB-106 §S3.4 (R1): it names
    bootstrap as registering the address, and calls nothing a manual step."""
    flat = normalise(task)
    out: list[str] = []
    if not re.search(r"\bbootstrap\b.{0,40}\bregisters?\b.{0,40}\baddress\b", flat):
        out.append(f"the Sandesh task does not name bootstrap as registering the address: {task!r}")
    if re.search(r"\bmanual\b", flat):
        out.append(f"the Sandesh task still calls its registration manual: {task!r}")
    return out


class RegistrationWordsTest(_Case):
    """CR-MDB-106 §S3 (AC5): without ``--register``, the Setup section's registration task names
    ``modelb-axi init --register`` and ``project-create … --write-env``, and no Setup task says
    "manual in scaffold v1" or pastes a key; in multi mode the Sandesh task names bootstrap as
    registering the address."""

    def setup_of(self, **fields) -> str:
        self.init_ok(**fields)
        return setup_body(self.text("AGENTS.md"))

    def test_the_registration_task_names_init_register_and_project_create(self):
        for mode, crucible in (("solo", "detected"), (MULTI, "detected"), ("solo", "absent")):
            with self.subTest(mode=mode, crucible=crucible):
                self.target = self.root / f"proj-{mode.replace(':', '')}-{crucible}"
                self.install_with(crucible=crucible)
                body = self.setup_of(mode=mode)
                tasks = _registration_tasks(body)
                self.assertEqual(len(tasks), 1, body)
                self.assertEqual(registration_route_findings(tasks[0]), [], tasks[0])
                self.assertEqual(retired_registration_words(body), [], body)

    def test_the_multi_sandesh_task_names_bootstrap_as_registering_the_address(self):
        body = self.setup_of(mode=MULTI)
        tasks = units_with(body, re.escape(f"mainline - {PROJECT.lower()}"))
        self.assertEqual(len(tasks), 1, body)
        self.assertEqual(sandesh_task_findings(tasks[0]), [], tasks[0])


# ------------------------------------------------------------------ detectors, proven ----

class SetupDetectorsOnSyntheticTextTest(unittest.TestCase):
    """Each detector bites on a defect and passes a conforming text."""

    TODAY = "2026-10-02"
    CRU = _remediation("crucible")
    SAN = _remediation("sandesh")
    #: MIGRATED at CR-MDB-118 (§S1.2, ruling 5): the direnv task is carried in every mode.
    DIRENV_TASK = (
        "- [ ] Install direnv and its shell hook (`direnv hook fish | source`), then run "
        "`direnv allow` in each directory with an `.envrc`\n"
    )
    GOOD_SOLO = (
        "- [x] Scaffold via `modelb-axi init` — 2026-10-02\n"
        # MIGRATED at CR-MDB-106 (§S3.1; was "Register the project in Crucible and paste the key
        # into `.env` (`CRUCIBLE_PROJECT_KEY=`) — manual step"): the task names its two routes.
        "- [ ] Register the project on the Crucible board, which writes its key into `.env` "
        "(`CRUCIBLE_PROJECT_KEY=`): `modelb-axi init --register` for a new project, or "
        "`project-create … --write-env` with the project's client\n"
        + DIRENV_TASK +
        "- [ ] Confirm the remote owner matches `REPO_OWNER` in `.env`\n"
    )
    #: MIGRATED at CR-MDB-118 (§S1.2): the Track launch sets the Track's orchestrator beside its
    #: address (was `env SANDESH_ADDRESS="Track <N> - P" pi`); the direnv steps moved to
    #: DIRENV_TASK.
    TRACK_LAUNCH = '`env WORKFLOW_ORCHESTRATOR=track<N>-p SANDESH_ADDRESS="Track <N> - P" pi`'
    SANDESH_TASK = (
        # MIGRATED at CR-MDB-106 (§S3.4): bootstrap registers the address.
        "- [ ] Sandesh setup + register (`P`, `Mainline - P`) — bootstrap registers the address "
        "in every session; launch a Track with "
        + TRACK_LAUNCH + "\n"
    )

    def findings(self, body: str, **kw) -> list[str]:
        return setup_task_findings(body, today=self.TODAY, project="P", token="p", **kw)

    #: CR-MDB-057 §S3's project-meta task, conforming. MIGRATED at CR-MDB-118 (§S1.2): it
    #: registers and writes under "$WORKFLOW_ORCHESTRATOR" (was the label ``vidushi-p``).
    #: MIGRATED at CR-MDB-082 (§S5.5, R7): the exclusion names MODELB_VERSION too.
    REF = ORCHESTRATOR_REF
    EXCEPT = ", except `CRUCIBLE_PROJECT_KEY` and `MODELB_VERSION`,"
    META_TASK = (
        f"- [ ] Once the key is filled, register the orchestrator (`register --agent {REF} "
        f"--role ORCHESTRATOR`), then mirror the root `.env`'s keys{EXCEPT} "
        f"with `project-meta --set KEY=VALUE … --agent {REF}`; "
        "re-run it whenever `.env` changes\n"
    )

    def with_meta(self, task: str | None = None, *, multi: bool = False) -> str:
        """GOOD_SOLO with the project-meta task directly after the registration task (and the
        Sandesh task after it in multi mode)."""
        lines = self.GOOD_SOLO.splitlines(True)
        body = lines[0] + lines[1] + (self.META_TASK if task is None else task)
        return body + (self.SANDESH_TASK if multi else "") + "".join(lines[2:])

    def meta(self, body: str, **kw) -> list[str]:
        kw.setdefault("label", "vidushi-p")
        kw.setdefault("multi", False)
        return project_meta_task_findings(body, project="P", **kw)

    def test_the_registration_detector_still_finds_one_task_beside_the_project_meta_task(self):
        self.assertEqual(self.findings(self.with_meta(), multi=False), [])
        self.assertEqual(self.findings(self.with_meta(multi=True), multi=True), [])
        merged = self.GOOD_SOLO.replace("client\n", "client; then " + self.META_TASK[6:])
        self.assertTrue(self.findings(merged, multi=False),
                        "a registration task merged into the project-meta task is not one")

    def test_project_meta_task_passes_conforming_solo_and_multi_text(self):
        self.assertEqual(self.meta(self.with_meta()), [])
        self.assertEqual(self.meta(self.with_meta(multi=True), multi=True), [])

    def test_project_meta_task_bites_on_each_defect(self):
        meta = self.META_TASK
        late = self.GOOD_SOLO + meta
        for why, body, kw in (
            ("no task", self.GOOD_SOLO, {}),
            ("two tasks", self.with_meta(meta + meta), {}),
            ("not directly after the registration", late, {}),
            ("after the Sandesh task", self.GOOD_SOLO.replace(
                "- [ ] Confirm", self.SANDESH_TASK + meta + "- [ ] Confirm"), {"multi": True}),
            ("no orchestrator registration", self.with_meta(meta.replace(
                f"register the orchestrator (`register --agent {self.REF} --role ORCHESTRATOR`), "
                "then ", "")), {}),
            ("registration after project-meta", self.with_meta(
                f"- [ ] Mirror the root `.env`'s keys{self.EXCEPT} with "
                f"`project-meta --set KEY=VALUE --agent {self.REF}` after `register --agent "
                f"{self.REF} --role ORCHESTRATOR`; re-run it whenever `.env` changes\n"), {}),
            ("the write has no --agent", self.with_meta(meta.replace(
                f" … --agent {self.REF}`", "`")), {}),
            ("the <label> placeholder", self.with_meta(meta.replace(self.REF, "<label>")), {}),
            # MIGRATED at CR-MDB-118 (§S1.2; was "another label", vidushi-q): the literal name,
            # and the retired key's variable, are each refused.
            ("the literal name", self.with_meta(meta.replace(self.REF, "vidushi-p")), {}),
            ("the retired key", self.with_meta(meta.replace(self.REF, '"$ORCHESTRATOR_LABEL"')),
             {}),
            ("the key mirrored", self.with_meta(meta.replace(
                self.EXCEPT, ", except `MODELB_VERSION` (`project-meta --set "
                "CRUCIBLE_PROJECT_KEY=x`)")), {}),
            ("the key not left out", self.with_meta(meta.replace(
                self.EXCEPT, ", except `MODELB_VERSION`,")), {}),
            # MIGRATED at CR-MDB-082 (§S5.5, R7): the version is left out as the key is.
            ("the version mirrored", self.with_meta(meta.replace(
                self.EXCEPT, ", except `CRUCIBLE_PROJECT_KEY` (`project-meta --set "
                "MODELB_VERSION=x`)")), {}),
            ("the version not left out", self.with_meta(meta.replace(
                self.EXCEPT, ", except `CRUCIBLE_PROJECT_KEY`,")), {}),
            ("no re-run", self.with_meta(meta.replace("; re-run it whenever `.env` changes",
                                                      "")), {}),
            ("the overlay, not the root .env", self.with_meta(meta.replace(
                "`.env`", "`.env.local`")), {}),
        ):
            with self.subTest(why=why):
                self.assertTrue(self.meta(body, **kw), body)

    def test_project_meta_task_remediation_first_both_ways(self):
        first = self.META_TASK.replace(
            "Once the key", f"Crucible is absent — first: {self.CRU}. Then: Once the key")
        self.assertEqual(self.meta(self.with_meta(first), crucible_absent=True), [])
        self.assertTrue(self.meta(self.with_meta(), crucible_absent=True),
                        "absent Crucible without its remediation")
        late = self.META_TASK.replace("changes", f"changes; first: {self.CRU}")
        self.assertTrue(self.meta(self.with_meta(late), crucible_absent=True),
                        "remediation last")

    def test_setup_tasks_pass_conforming_solo_and_multi_text(self):
        self.assertEqual(self.findings(self.GOOD_SOLO, multi=False), [])
        self.assertEqual(self.findings(self.GOOD_SOLO + self.SANDESH_TASK, multi=True), [])

    def test_setup_tasks_bite_on_each_missing_task(self):
        # MIGRATED at CR-MDB-118 (§S1.2): the direnv task is one of the solo tasks.
        for drop, word in (("Scaffold via", "scaffold"), ("Register the", "registration"),
                           ("Install direnv", "direnv"), ("Confirm the remote", "REPO_OWNER")):
            with self.subTest(drop=word):
                body = "".join(ln for ln in self.GOOD_SOLO.splitlines(True) if drop not in ln)
                self.assertEqual(len(self.findings(body, multi=False)), 1, body)
        self.assertTrue(self.findings(self.GOOD_SOLO, multi=True), "multi without Sandesh task")
        self.assertTrue(self.findings(self.GOOD_SOLO + self.SANDESH_TASK, multi=False),
                        "a solo Setup section with a Sandesh task")
        self.assertTrue(self.findings(self.GOOD_SOLO.replace("`.env` (", "`.env.local` ("),
                                      multi=False), "the key sent to .env.local")

    def test_setup_tasks_bite_on_a_sandesh_task_missing_a_step(self):
        # MIGRATED at CR-MDB-118 (§S1.2): the direnv steps are cut from DIRENV_TASK, in both
        # modes; the Sandesh task's cuts are the launch line and each of its two settings,
        # and the old launch form is refused.
        for cut, new in (
                ("launch a Track with " + self.TRACK_LAUNCH, ""),
                ("WORKFLOW_ORCHESTRATOR=track<N>-p ", ""),
                (' SANDESH_ADDRESS="Track <N> - P"', ""),
                ("track<N>-p", "track<N>-q"),
                ("env WORKFLOW_ORCHESTRATOR=track<N>-p ", "env ")):
            with self.subTest(cut=cut[:24]):
                task = self.SANDESH_TASK.replace(cut, new)
                self.assertNotEqual(task, self.SANDESH_TASK)
                self.assertTrue(self.findings(self.GOOD_SOLO + task, multi=True), task)
        for cut in ("Install direnv and its shell hook (`direnv hook fish | source`), then ",
                    "run `direnv allow` in each directory with an `.envrc`"):
            for multi in (False, True):
                with self.subTest(cut=cut[:20], multi=multi):
                    body = self.GOOD_SOLO.replace(cut, "") + (self.SANDESH_TASK if multi else "")
                    self.assertNotEqual(body, self.GOOD_SOLO)
                    self.assertTrue(self.findings(body, multi=multi), body)

    def test_remediation_first_both_ways(self):
        first = self.GOOD_SOLO.replace(
            "Register the", f"Crucible is absent — first: {self.CRU}. Then: Register the")
        self.assertEqual(self.findings(first, multi=False, crucible_absent=True), [])
        self.assertTrue(self.findings(self.GOOD_SOLO, multi=False, crucible_absent=True),
                        "absent Crucible without its remediation")
        self.assertTrue(self.findings(first, multi=False), "a present Crucible's remediation")
        late = self.GOOD_SOLO.replace("client\n", f"client; first: {self.CRU}\n")
        self.assertTrue(self.findings(late, multi=False, crucible_absent=True), "remediation last")
        san = self.SANDESH_TASK.replace("Sandesh setup", f"Sandesh is absent — first: {self.SAN}. "
                                        "Then: Sandesh setup")
        self.assertEqual(self.findings(self.GOOD_SOLO + san, multi=True, sandesh_absent=True), [])
        self.assertTrue(self.findings(self.GOOD_SOLO + self.SANDESH_TASK, multi=True,
                                      sandesh_absent=True))

    def test_registration_route_findings_both_ways(self):
        """CR-MDB-106 §S3: the conforming registration task passes; each missing route and each
        retired word bites, and the old task bites on all four."""
        task = self.GOOD_SOLO.splitlines()[1]
        self.assertEqual(registration_route_findings(task), [])
        for why, bad in (
            ("no init --register", task.replace("`modelb-axi init --register` for a new project, "
                                                 "or ", "")),
            ("init without --register", task.replace("init --register", "init")),
            ("no project-create", task.replace("project-create", "project-meta")),
            ("no --write-env", task.replace(" --write-env", "")),
            ("manual in scaffold v1", task + " (registrations are manual in scaffold v1)"),
            ("pasting a key", task + "; or paste the key"),
        ):
            with self.subTest(why=why):
                self.assertNotEqual(bad, task)
                self.assertEqual(len(registration_route_findings(bad)), 1, bad)
        old = ("- [ ] Register the project in Crucible and paste the key into `.env` "
               "(`CRUCIBLE_PROJECT_KEY=`) — manual step (registrations are manual in scaffold v1)")
        self.assertEqual(len(registration_route_findings(old)), 4, old)

    def test_sandesh_task_findings_both_ways(self):
        """CR-MDB-106 §S3.4: bootstrap named as registering the address passes; its absence and
        the old manual step each bite."""
        self.assertEqual(sandesh_task_findings(self.SANDESH_TASK), [])
        no_bootstrap = self.SANDESH_TASK.replace("bootstrap registers the address in every "
                                                 "session; ", "")
        manual = self.SANDESH_TASK.replace("in every session;", "in every session; manual step "
                                           "(registrations are manual in scaffold v1);")
        old = no_bootstrap.replace("— ", "— manual step (registrations are manual in scaffold "
                                         "v1); ")
        for why, bad, count in (("no bootstrap", no_bootstrap, 1), ("manual", manual, 1),
                                ("the old task", old, 2)):
            with self.subTest(why=why):
                self.assertNotEqual(bad, self.SANDESH_TASK)
                self.assertEqual(len(sandesh_task_findings(bad)), count, bad)

    def test_setup_heading_count_ignores_fenced_code_and_counts_each_heading(self):
        self.assertEqual(setup_heading_count("## Setup\n- x\n"), 1)
        self.assertEqual(setup_heading_count("```\n## Setup\n```\n"), 0)
        self.assertEqual(setup_heading_count("## Setup\n## Setup tasks\n"), 2)
        self.assertEqual(setup_heading_count("## Setupx\n### Setup\n"), 0)
        self.assertEqual(setup_body("# T\n## Setup\n- a\n## Next\n- b\n"), "## Setup\n- a")

    def test_header_lines_both_ways(self):
        good = ("- Design contract: _fill in (`docs/research/PRD-….md`)_\n"
                "- Evidence base: _fill in_\n"
                f"- Ontology: `{ONTOLOGY_PATH}`\n")
        self.assertEqual(header_line_findings(good), [])
        for bad in (good.replace("- Evidence base: _fill in_\n", ""),
                    good.replace("Design contract: _fill in", "Design contract: `docs/x.md`"),
                    good.replace(ONTOLOGY_PATH, "crucible:docs/research/DN-model-b-language.md"),
                    good + "- Target release: 0.1.0\n",
                    good + "- Ontology: again\n"):
            with self.subTest(bad=bad[-40:]):
                self.assertTrue(header_line_findings(bad), bad)

    def test_workflow_rules_both_ways(self):
        # MIGRATED at CR-MDB-106 (§S3.5; was "- Registrations are manual — complete them from the
        # Setup section."): the registration rule names `init --register` and the Setup section;
        # the retired words bite.
        good = ("- The Crucible board holds the queue and the execution state; `docs/changes/` "
                "holds the specs.\n"
                "- Register the project with `modelb-axi init --register`; otherwise complete it "
                "from the Setup section.\n")
        self.assertEqual(workflow_rules_findings(good), [])
        for bad in (good.replace("and the execution state", ""),
                    good.replace("holds the specs", "holds the work"),
                    good.replace("from the Setup section", "in the queue README"),
                    good.replace("with `modelb-axi init --register`", "by hand"),
                    good + "- Registrations are manual in scaffold v1 — complete them from the "
                           "Setup section.\n",
                    good + "- Queue (`docs/changes/README.md`) holds STRUCTURE only.\n"):
            with self.subTest(bad=bad[-50:]):
                self.assertTrue(workflow_rules_findings(bad), bad)

    def test_units_split_bullets_so_a_rule_is_judged_in_one_bullet(self):
        split = ("- The Crucible board holds the queue.\n- And the execution state.\n"
                 "- `docs/changes/` holds the specs.\n- Registrations: the Setup section.\n")
        self.assertEqual(len(units(split)), 4)
        self.assertTrue(workflow_rules_findings(split), "a rule split over two bullets")


def consecutive_blank_lines(source: str) -> list[int]:
    """The 1-based line numbers in ``source`` that are a second blank line in a row."""
    lines = source.splitlines()
    return [i + 1 for i in range(1, len(lines))
            if not lines[i].strip() and not lines[i - 1].strip()]


# ------------------------------------------------------- project trust (Pi) line ----

#: CR-MDB-095 §S3.2 — the capability contract's project-trust line, by its normalised label.
_TRUST_LINE_RE = re.compile(r"^[-*]\s*project trust \(pi\)")
TRUST_LINE_VERBS = "the project trust (Pi) line does not name `init` and `modelb-axi agents`"
TRUST_LINE_RECORDS = "the project trust (Pi) line does not say the project root is recorded as trusted"
TRUST_LINE_SAVED_FALSE = "the project trust (Pi) line does not say a saved `false` is the exception"
TRUST_LINE_REMEDY = "the project trust (Pi) line does not name `/trust` from the project root"


def project_trust_line_findings(section: str) -> list[str]:
    """CR-MDB-095 §S3.2: exactly one unit of the capability-contract ``section`` is the
    "project trust (Pi)" line, and it states, on normalised text, that ``init`` and
    ``modelb-axi agents`` record the project root as trusted unless a saved ``false`` stands,
    otherwise ``/trust`` in Pi from the project root."""
    lines = [u for u in norm_units(section) if _TRUST_LINE_RE.match(u)]
    if len(lines) != 1:
        return [f"want exactly one project trust (Pi) line, got {len(lines)}"]
    line = lines[0]
    out = []
    if not (re.search(r"(?<![\w-])init\b", line) and "modelb-axi agents" in line):
        out.append(TRUST_LINE_VERBS)
    if not (re.search(r"\b(?:records?|writes?|marks?|saves?|sets?)\b", line)
            and re.search(r"\broot\b", line) and re.search(r"\btrusted\b", line)):
        out.append(TRUST_LINE_RECORDS)
    if not (re.search(r"\bunless\b", line) and re.search(r"\bsaved\b", line)
            and re.search(r"\bfalse\b", line)):
        out.append(TRUST_LINE_SAVED_FALSE)
    if not ("/trust" in line and re.search(r"\bfrom the project root\b", line)):
        out.append(TRUST_LINE_REMEDY)
    return out


class ProjectTrustContractLineTest(_Case):
    """CR-MDB-095 §S3.2 (AC5) — a real in-process ``init`` with Pi among the harnesses writes the
    capability contract's "project trust (Pi)" line stating the trust writer."""

    def test_the_scaffolded_project_trust_line_states_the_trust_writer(self):
        self.init_ok()
        content = self.text("AGENTS.md")
        section = md_section(content, "## Harness capability contract")
        self.assertTrue(section, f"precondition: the capability contract is rendered; {content!r}")
        self.assertEqual(project_trust_line_findings(section), [], section)


class ProjectTrustLineDetectorTest(unittest.TestCase):
    """The §S3.2 detector bites on each missing fact and passes a conforming line."""

    GOOD = ("## Harness capability contract (from the installation's recorded verdicts)\n"
            "- `uv`: present\n"
            "- project trust (Pi): this project's hooks and permission policy load only in a "
            "trusted project; `init` and `modelb-axi agents` record the project root as trusted "
            "unless a saved `false` stands; otherwise run `/trust` in Pi from the project root\n")
    #: The line as scaffolded before CR-MDB-095 ("run /trust" was the only route).
    OLD = ("## Harness capability contract (from the installation's recorded verdicts)\n"
           "- project trust (Pi): this project's hooks and permission policy under "
           "`.pi/extensions/`, and its stack skills under `.agents/skills/`, load only once the "
           "project is trusted: run `/trust` in Pi from the project root\n")

    def test_a_conforming_line_passes(self):
        self.assertEqual(project_trust_line_findings(self.GOOD), [])

    def test_the_pre_cr_line_is_reported_on_every_writer_fact(self):
        self.assertEqual(project_trust_line_findings(self.OLD),
                         [TRUST_LINE_VERBS, TRUST_LINE_RECORDS, TRUST_LINE_SAVED_FALSE])

    def test_each_missing_fact_bites_alone(self):
        cases = {
            "no agents verb": (("`init` and `modelb-axi agents` record", "`init` records"),
                               TRUST_LINE_VERBS),
            "not recorded": (("record the project root as trusted unless",
                              "leave the project root unless"), TRUST_LINE_RECORDS),
            "no saved false": (("unless a saved `false` stands", "always"),
                               TRUST_LINE_SAVED_FALSE),
            "no /trust": (("otherwise run `/trust` in Pi from the project root", "otherwise ask"),
                          TRUST_LINE_REMEDY),
        }
        for label, ((old, new), fault) in cases.items():
            with self.subTest(case=label):
                self.assertIn(old, self.GOOD, "precondition: the fixture carries the phrase")
                self.assertEqual(project_trust_line_findings(self.GOOD.replace(old, new)), [fault])

    def test_exactly_one_line_is_wanted(self):
        line = self.GOOD.splitlines()[-1] + "\n"
        self.assertEqual(project_trust_line_findings(self.GOOD + line),
                         ["want exactly one project trust (Pi) line, got 2"])
        self.assertEqual(project_trust_line_findings(self.GOOD.replace(line, "")),
                         ["want exactly one project trust (Pi) line, got 0"])


class EmitPlanLayoutTest(unittest.TestCase):
    """F6 — ``_emit_plan`` (modelb_axi/scaffold.py) keeps no double blank line where its
    orchestrator ``label`` was removed (§S2)."""

    def test_emit_plan_has_no_double_blank_line(self):
        source = inspect.getsource(scaffold._emit_plan)
        self.assertEqual(consecutive_blank_lines(source), [],
                         "_emit_plan has a double blank line (lines relative to its def)")

    def test_consecutive_blank_lines_both_ways(self):
        self.assertEqual(consecutive_blank_lines("def f():\n    a = 1\n\n    b = 2\n"), [])
        self.assertEqual(consecutive_blank_lines("def f():\n    a = 1\n\n\n    b = 2\n"), [4])
        self.assertEqual(consecutive_blank_lines("def f():\n    a = 1\n\n    \n    b = 2\n"), [4])


if __name__ == "__main__":
    unittest.main()
