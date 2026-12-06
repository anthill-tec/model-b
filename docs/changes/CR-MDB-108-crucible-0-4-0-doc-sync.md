# CR-MDB-108 — Crucible 0.5.0 doc-sync: the skills, report bundles, stack files and hooks follow the released clients

**Status:** COMPLETED (plan 268, cycles 333–339; VERIFY required four fixes (F1–F4), fixed in the
`VERIFY findings (F1–F4)` cycle with two more lines of the same kind; pre-merge gate 12,202 results, 0 failed,
1 skip (the three known `test_skill_bundle_guards` failures cleared); empty `HOME` 12,166/0/12; clean runner
12,013/0/26; coverage 6337/6856, 92.4%, unchanged). Spec drafted 2026-11-30 from the gap analysis and the user's rulings (filed 2026-11-21 on
Crucible's #1622; widened the same day with its #1520 and #1522; gap analysis 2026-11-30: the five
`crucible-report-*` bundles and the crucible skill's references join, the `sys.path` fix splits out to
CR-MDB-116, the gate's explicit coverage flags go). Pre-review: ran 2026-11-30 (`CR-MDB-108-SPEC-REVIEW`); its
findings P1–P5 and notes N1–N7 folded the same day, the code side (P1, P2) split out to CR-MDB-117 by the
user's ruling. **Retargeted to Crucible 0.5.0 (user, 2026-12-06, on Crucible's #1839):** the 0.4.0 scope stands and
§S11 adds the 0.5.0 deltas; the gap analysis re-measures against the installed 0.5.0 clients when the CR starts,
and the pre-review re-runs on the added scope. **Gap analysis re-measured 2026-12-06 against the installed 0.5.0
clients:** the baseline is unchanged (the three known `test_skill_bundle_guards` failures, 1 skip);
`CLIENT_VERBS` lacks `lint`, `project-create`, `release-notes`, `run` and `runs`; no flag drift in any shipped
surface; three shipped files describe tier behaviour 0.5.0 replaced and join §S11 (user, 2026-12-06: the mvn
hook, the java-stack skill with `quarkus.toml`, and `arduino.toml`), and §S11 becomes its own cycle (user,
2026-12-06). Points stay 13. Pre-review: ran — 13 points, a hook, another project's surface
(`CR-MDB-108-SPEC-REVIEW`, 2026-12-06); its findings F1–F6 folded the same day with the user's rulings: §S11
states only the client's `in-flight` answer (PRD D6); the prose criteria are reviewed, not tested, and RED adds no
new prose pin (PRD D6, 2026-12-06); VERIFY runs the full suite until CR-MDB-083 merges; CR-MDB-084 and CR-MDB-087
depend on this CR on the board. At cycle 334 (user, 2026-12-06): the re-rendered `generator/agents/python-*` are
copied into the tracked `.pi/agents/python-*` and committed by path with them, an exception to `AGENTS.md`'s
"never commit a change to them meanwhile" so `tests.test_client_run_rule`'s and
`tests.test_axi_envelope_read_whole`'s byte-identity checks hold; `.pi/sol-pi.json` stays uncommitted and the
untrack still waits for CR-MDB-094.
**Type:** doc-sync (the released Crucible client surface)
**Priority:** P1 — release 1.0.0, wave 2, the next CR after CR-MDB-095 (board-authoritative: read `queue`).
**Depends on:** none on the board. Off the board: Crucible 0.5.0 installed locally (released 2026-12-06; 0.4.0
installed 2026-11-21).
**Labels:** crucible, doc-sync, skills, stacks, hooks
**Points:** 13 (the scale's top; the user kept the texts and the generated side in one CR, 2026-11-30).
**Design reference:** PRD-model-b-rationalization D7 (Crucible V2 client contract); DN-multi-harness-deploy-model
§D25 (no project names in what Model B ships, 2026-11-18) and §D26; `skills-src/CRUCIBLE-HANDOVER.md` (the
report bundles are Model B's); Crucible's `CHANGELOG.md` § `[0.4.0] - 2026-11-21` and its requests #1520, #1522, #1613
(CR-CRU-252), #1615 (CR-CRU-222), #1619 (CR-CRU-259..264) and #1622; its `CHANGELOG.md` § `[0.5.0]` and #1839.

## Context

Crucible 0.4.0 changed the client surface that Model B's skills, stack files, templates and hooks describe.
The user ruled (2026-11-13, 2026-11-20, 2026-11-21) that one doc-sync CR carries it, filed once the release
notes and changelog were in hand. A smoke run of Model B's own suite on the 0.4.0 client passed (83/0).

**Measured at the gap analysis (2026-11-30, the installed 0.4.0 clients):**

- **The report bundles are stale and carry project names.** The crucible skill names the Model-B-owned
  `crucible-report-<stack>` bundles as the per-stack authority, but they predate 0.4.0: the python bundle
  describes JUnit XML ingest and `regression --coverage` for every gate, the rust bundle nextest's JUnit report.
  They also carry project names (`verify-office-assistant` in the python bundle; `red-nai-042` and
  `nai_runtime` in the rust bundle), which DN §D25 (2026-11-18) forbids. `skills-src/crucible/references/*.md`
  route to them.
- **The installed clients' surface:** every client has `lint`, `runs`, `run`, `release-notes`,
  `project-create`; the rust client keeps `clippy`, `workspace-clippy`, `regression-ingest` and
  `workspace-regression` beside `lint`. `pre-merge-gate` takes `--suites`, `--skip-lint` and `--skip-check`.
- **Three tests fail on develop since 0.4.0 was installed** (accepted at CR-MDB-095's sign-off):
  `tests/test_skill_bundle_guards.py` `BundleEndpointTierAndVerbTest`'s
  `test_client_examples_use_verbs_the_released_clients_expose` (its `CLIENT_VERBS` lacks the new verbs) and
  two subtests of `test_the_released_flag_checker_bites_on_a_flag_the_verb_lacks` (the rust `regression` now
  accepts `--cycle`). This CR makes them pass.
- **CR-CRU-192 holds:** `pre-merge-gate` without `--cov-source` takes the source from the project's
  `[tool.coverage.run]`, which Model B's `pyproject.toml` declares, and the python client erases stale
  coverage data itself before a coverage run (`coverage.CoverageData(...).erase(parallel=True)`).
- **CR-CRU-189 holds:** the suite reports 4913 tests as 12,179 results (CR-MDB-095 recorded the baselines).
- **Unchanged and still right:** `block-direct-python-test` blocking `python -m xmlrunner` (a direct run is
  still a direct run).

## Scope

1. **No board, no run (#1619 A1, CR-CRU-259, #1613 CR-CRU-252).** The crucible skill's § Connection, the
   briefs and the DN (~L832) say a client reaches the board its project's or its install's `crucible.toml`
   declares in `[client] url`, and refuses when neither declares one; never a port ("the briefs" are the
   crucible skill's brief guidance and `crucible-register`'s). Model B's own
   `crucible.toml` comment ("keeps Model B on the shipped default board") is re-worded: the shipped file
   declares no board. `tests/test_crucible_project_config.py`'s `CONNECTION_STATEMENTS` and its GOOD sample
   move with the text. The skill's "never run a client from a checkout of the Crucible project" rule
   (L110–114; Crucible #1522) loses its premise, since the shipped `crucible.toml` declares no board: it
   becomes "a project runs Crucible's installed clients", which Crucible's own repository, running its own
   checkout against its own board, does not contradict (user, 2026-11-21); each
   `skills-src/crucible/references/*.md` pointer to that rule follows it. The `crucible.toml` that
   `modelb-axi init` writes is CR-MDB-117's.
2. **The python stack (#1619 A3, CR-CRU-261; #1520, CR-CRU-224).** The python gate's tier dispatch: The python stack's material states that the
   gate runs a `python3 -m unittest discover -s <dir>/<tier>` script as that tier's verb, without `-t`, so a
   test module imports the project's own test package and never puts its own directory on `sys.path`.
   **Model B's own suite conforms (user, 2026-11-21) in CR-MDB-116,** split out at this CR's gap analysis
   (user, 2026-11-30). The `[python] runner = "pytest"` declaration of a pytest project is named where the
   stack's material describes the runner.
3. **The bun stack's declaration (CR-CRU-222, CR-CRU-265, the notes' bun section).** The
   `block-direct-bun-test` hook (docstring ~L70–72, REASON ~L138) and the bun templates name the
   `crucible.targets` entry's `"test": true` marker and its `junit`, never `crucible.testScript` or
   `crucible.reportPath`; `regression` runs the marked entry, else `bun test`; `--tests` entries are written
   relative to the package directory. `tests/test_client_path_anchoring.py`'s runner-line checks move with them.
4. **The rust stack's gate envelope.** `stage: "lint"` (was `clippy`), `lint-gate-abort`, `--skip-lint`
   (`--skip-clippy` its alias); every run streams through nextest 0.9.130 or later; `--ignore-run-fail` retired.
5. **Every stack's verbs, where the skill names them.** The `lint` verb and the gate's lint stage
   (`lint-not-declared` when a project declares none); `regression` measures coverage only with `--coverage`;
   `runs`/`run`; `pre-merge-gate --suites`; `release-notes --release`; the python `[python] runner`.
6. **xmlrunner has left the python client (Crucible #1520, CR-CRU-224, user 2026-11-21).** A unittest run
   streams its results through the client's own runner, with no `TEST-*.xml` and no `ingest junit:` line.
   The python stack file, its templates, `sub-agent-procedure.md`'s report-file note and `AGENTS.md`'s JUnit
   lines stop naming xmlrunner, `TEST-*.xml` and JUnit for a unittest run (a pytest run still writes its
   JUnit report). The bootstrap skill's Step 0.7, the installer's `xmlrunner` probe, `PYTHON_VENV_ROUTE`,
   `init`'s Setup task and the install guide are CR-MDB-117's (user, 2026-11-30).
7. **The report bundles and the skill's references (user, 2026-11-30).** The five `crucible-report-*`
   bundles (`skills-src/crucible-report-{python,bun,rust,java,arduino}/SKILL.md`) and
   `skills-src/crucible/references/*.md` describe the 0.4.0 clients, each as §S1–§S6 state for its stack, and
   name no project: every example uses a placeholder agent id (`CR-<ACRONYM>-<n>-<cycle>-<ROLE>`) and a
   placeholder crate, module or path (DN §D25). `skills-src/CRUCIBLE-HANDOVER.md` records that the bundles
   were synced to Crucible 0.5.0 by this CR; `AGENTS.md`'s bundle row ("Imported from Crucible
   (byte-identical…)") says they are Model B's, maintained by each Crucible release's doc-sync, in a form
   `tests/test_worktree_layout_and_bundles.py`'s `AgentsMdBundleListTest` still parses; and
   `tests/test_coverage_gate.py`'s `CrucibleReportPythonUnchangedTest` (the bundle unchanged against develop) is
   retired with the reason.
8. **The gate procedure (user, 2026-11-30; CR-CRU-192).** `AGENTS.md`'s pre-merge gate and the crucible
   skill's gate guidance drop the explicit `--cov-source …` (the client reads the project's
   `[tool.coverage.run]`) and the hand-erase of `.coverage*` (the client erases stale data itself);
   `tools/coverage-check.py` still reads the `coverage.lcov` the gate writes. No `AGENTS.md` command names
   `--cov-source`, the `regression --coverage` example included. `references/python.md` states the same: the
   client's default source is the project's coverage config, it erases stale data itself, and subprocess
   coverage needs coverage.py 7.14 or later. `tests/test_coverage_gate.py`'s guards that require the old
   procedure (`GATE_CHECKS`, `STEP_1`, `STEP_2`, `cov_source_findings`, its `AGENTS.md` sample and
   `DELTA_CHECKS`) are reversed to require its absence.
9. **The verb lists the guards hold** follow the installed clients: `tests/test_skill_bundle_guards.py`'s
   `CLIENT_VERBS` and its flag-checker fixtures (the rust `regression` takes `--cycle`), so the three failures
   above pass.
10. **The guards move with the text:** each cycle runs, beside its own modules, every module that reads a file
   it changes (`grep -l <file> tests/*.py`), and every module that reaches a changed stack by its id or through
   the rendered `generator/agents/*.md` (`grep -l <stack> tests/*.py`), and migrates the ones that pin the old
   wording, or reverses the ones that require it, the meta guards (`tests/test_skill_bundle_guards_meta.py`)
   included. It adds no new pin of prose (PRD D6, 2026-12-06; user, 2026-12-06): the criteria that are prose are
   reviewed, not tested. With §S11 that reaches `tests/test_generator_role_contract.py`'s check that the arduino
   guidance calls HIL unreachable from the host (reversed) and `tests/test_pi_agent_definitions.py`'s
   `CRUCIBLE_REFERENCE_PINNED["arduino"]` (migrated). The four templates' "Two client gaps are known" sentence
   (the python client drives unittest only; `bun-crucible.py test` takes no test-name filter), which 0.5.0 makes
   false (`[python] runner = "pytest"`; bun `test --name`), states no client gap as known, and
   `tests/test_client_run_rule.py`'s known-gaps guard moves with it (user, 2026-12-06, found at cycle 334's
   GREEN; cycle 335).
11. **The 0.5.0 deltas (user, 2026-12-06; Crucible's 0.5.0 changelog § Upgrading, #1839).** Where the skills,
   the report bundles and the stack files describe them: python's `[targets]` is a table (declaration schema
   v13) — the python material (`references/python.md`, `crucible-report-python`, `generator/stacks/python.toml`)
   states the declared suites, one `[targets."<tier>"]` or `[targets."<tier>/<label>"]` entry each naming
   `framework` (`unittest` or `pytest`), `start_dir` and optionally `pattern`, which `pre-merge-gate` composes,
   each run alone under its key's tier with `e2e` excluded, a malformed entry refused before anything runs, and a
   project declaring none keeping its one whole-suite gate, beside §S2's tier dispatch; a second CR's plan on a
   lane is refused with HTTP 409 `code: in-flight`, naming `openCr` and `openPlanId` — the client's answer only:
   what the orchestrator does about a refusal is PRD D6's and `orchestration-common`'s (CR-MDB-109), and no
   skill or bundle restates it (user, 2026-12-06, on the pre-review's F1); a gate whose only run fails answers `ok: false`
   (`gate-suite-failed`, or `gate-suite-unreported` for a run filed with no counts) while its exit is
   unchanged; rust `e2e` and Maven `e2e` run only with a declared tier, and Maven `module` only with `--module`
   or a declared `module` profile (`tier-run-undeclared`), and
   a tier run that selects nothing is refused (`tier-selection-empty`); each tier verb runs the tests its kind
   names (user, 2026-12-06): rust `unit` runs the lib, bin and proc-macro tests and `integration` only the
   `tests/` targets, a declared `[profile.unit]` or `[profile.integration]` runs instead and an explicit
   `--profile` against it is refused, and `e2e` loses `--profile`; Maven `integration` runs `clean verify`
   and files only failsafe's reports, a `pom.xml` profile whose id is the tier takes the verb over, and a
   `--profile` no `pom.xml` or `~/.m2/settings.xml` declares is refused; arduino `unit` runs `tests/native`,
   `integration` `tests/sim` and `e2e` `tests/hil`, a declared `junit-<tier>` target runs instead, a tier with
   neither its directory nor a declared target answers `tier-run-undeclared`, and a run whose reports hold no
   case, or only skipped ones (a `tests/hil` run with no board attached among them), is refused with
   `tier-selection-empty` and files nothing; the scoped gate (`--scope`,
   `scopeSelection`, `wouldScope`) and `--hermetic` are described as the clients offer them. Adopting either
   in Model B's own briefs or gate stays with CR-MDB-114 and CR-MDB-115; `init`'s `[targets]` table is
   CR-MDB-117's. Three files that describe the replaced tier behaviour move with it (gap analysis, user
   2026-12-06): `block-direct-mvn-test`'s reason sends a failsafe run to `integration` and names `e2e` as the
   declared `e2e` profile's run, its `module` line needs `--module` or a declared `module` profile, its
   `regression` measures coverage only with `--coverage`, and its docstring lists `integration` (with
   `tests/test_client_path_anchoring`'s `RUNNER_HOOK_REASONS` row); the
   java-stack skill (`generator/skills/java-stack/SKILL.md` and its references) and `generator/stacks/quarkus.toml`
   state `integration` as failsafe's run and `e2e`, `e2e --native` and `--failsafe-only` as runs of a declared
   `e2e` profile, `module` with `--module` or a declared `module` profile, and `regression`'s coverage only with
   `--coverage` (with `tests/test_stack_reference_material`'s pins); `generator/stacks/arduino.toml` states
   `integration` as `tests/sim` and `e2e` as `tests/hil` through the client, no longer as tiers a host run never
   reports, and the arduino client's `regression` as shipped, no longer as a verb still to come. CR-MDB-087 and CR-MDB-084 build on that text; their own scope is unchanged.

## Non-goals

- **Model B's own gate step 1 (`ruff check`) stays a separate step** (user, 2026-11-21): no `[lint]` table in
  Model B's `crucible.toml`.
- **Left to their own CRs:** `--cycle` on every run (CR-MDB-083, #1619 A2); the arduino `CRUCIBLE_STREAM`
  make contract (CR-MDB-084); the go stack (CR-MDB-080); `project-create` (CR-MDB-106); the per-modality test
  tools (CR-MDB-099); the tiers, the pyramid and the orchestrator rules (CR-MDB-109).

## Acceptance criteria

Prose criteria are **(reviewed, not tested)** (user, 2026-12-06; PRD D6, 2026-12-06): VERIFY checks them by
reading the text against the installed clients' `--help`. A test one names is an existing guard migrated or
reversed under §S10; none is added.

- [ ] **AC1 — connection (§S1). (reviewed, not tested)** The crucible skill's § Connection states that a client reaches the board the
      first `crucible.toml` declaring a non-empty `[client] url` names (the project's, then the install's) and
      refuses when neither does, naming no port; the checkout rule reads "a project runs Crucible's installed
      clients"; Model B's own `crucible.toml` comment and the DN state the same; `CONNECTION_STATEMENTS` passes.
- [ ] **AC2 — python (§S2, §S6). (reviewed, not tested)** No surface this CR owns names xmlrunner, `TEST-*.xml` or a JUnit ingest for a
      unittest run (CR-MDB-117's surfaces excepted); the python material states the streamed runner, the tier
      dispatch without `-t` (no test module edits `sys.path`) and `[python] runner = "pytest"`;
      `block-direct-python-test` still blocks `python -m xmlrunner`.
- [ ] **AC3 — bun (§S3). (reviewed, not tested)** No shipped surface names `crucible.testScript`, `crucible.reportPath` or
      `crucible.rawReport` except as refused keys; the hook and the bun material name the `crucible.targets`
      entry's `"test": true` marker and its `junit` or `stream`, `regression` running the marked entry (else
      `bun test`), and
      `--tests` relative to the package directory.
- [ ] **AC4 — rust (§S4). (reviewed, not tested)** The rust material (`generator/stacks/rust.toml`,
      `generator/skills/rust-stack/references/orchestration.md`, `references/rust.md`, `crucible-report-rust`)
      names the gate's `lint` stage (`stage: "lint"`, `lint-gate-abort`, `--skip-lint` with `--skip-clippy` its
      alias), every run streamed through nextest 0.9.130 or later (no nextest JUnit report named except where
      `auto-ingest` reads one), and no `--ignore-run-fail`.
- [ ] **AC5 — every stack's verbs (§S5, §S9).** Where the skills name a client's verbs, they name `lint` and the
      gate's lint stage (`lint-not-declared`), `regression` measuring coverage only with `--coverage`,
      `runs`/`run`, `pre-merge-gate --suites` and `release-notes --release`; `CLIENT_VERBS` matches the installed
      clients and `tests.test_skill_bundle_guards` passes in full.
- [ ] **AC6 — the bundles (§S7). (reviewed, not tested)** Each `crucible-report-*` bundle describes its installed
      (0.5.0) client as AC2–AC5 and AC9 state, and no `crucible-report-*` bundle, no
      `skills-src/crucible/references/*.md` file and no file this CR edits names a project, except
      `generator/stacks/arduino.toml`, `generator/stacks/quarkus.toml` and the java-stack skill, whose names are
      CR-MDB-084's and CR-MDB-087's (`office-assistant`, `nai`, or any other project's name or path).
- [ ] **AC7 — the gate procedure (§S8). (reviewed, not tested)** No `AGENTS.md` command and no crucible skill or reference text carries
      `--cov-source` or a hand-erase of `.coverage*`; `references/python.md` states the project-config default,
      the client's own erase and coverage.py 7.14; `tests.test_coverage_gate` requires the new procedure; the
      coverage check still reads the gate's `coverage.lcov`.
- [ ] **AC8 — standing gates.** `ruff check` exits 0; no test module and no skip is added; every module a cycle
      names, and every module reading a file it changes, passes through the client; the generated definitions
      are re-rendered (`generator/build.py --check` clean); VERIFY runs the full suite once, without coverage,
      with a real `HOME` and an empty one, and the empty one stays empty (the full suite until CR-MDB-083 merges,
      user 2026-12-06).
- [ ] **AC9 — the 0.5.0 deltas (§S11). (reviewed, not tested)** Each delta §S11 lists is stated where a skill, bundle or stack file
      describes that surface, against the installed 0.5.0 clients; no shipped text describes the 0.4.0
      behaviour it replaces (a gate's lone failing run answering `ok: true`, an undeclared rust or Maven tier
      running, python's `[targets]` as anything but a table, a rust `unit` run as `--lib`, a Maven
      `integration` run filing surefire's reports, a Maven `e2e` run as failsafe's undeclared run, an arduino
      `integration` refused for want of a declared target where `tests/sim` exists, the arduino `regression` as a
      verb still to come, a `regression` measuring coverage without `--coverage`).

## Non-goals (added at the gap analysis)

- **Model B's own `sys.path` edits:** CR-MDB-116.
- **Adopting `--hermetic`** in briefs or the gate: CR-MDB-114's gap analysis.
- **The code side** (bootstrap's Step 0.7, `PYTHON_VENV_ROUTE`, the installer's `xmlrunner` probe, `init`'s
  Setup task, the install guide, the scaffolded `crucible.toml` comment): CR-MDB-117.
- **The arduino and quarkus stack files' project names:** CR-MDB-084's and CR-MDB-087's.
- **The `go` and `eda` clients** (in the 0.5.0 manifest): the guards' `CLIENT_KEYS` stay the five generated
  stacks; each joins with its stack, CR-MDB-080 and CR-MDB-102.

## Cycle plan

RED commits its failing tests on their own; GREEN makes them pass in the same cycle. Every run carries the
cycle (`--cycle <id>`). Each cycle runs its modules plus every module reading a file it changes, with
`tests.test_suite_hygiene` last. RED migrates or reverses only the existing guards that pin the replaced
wording (§S10) and adds no new pin of prose (user, 2026-12-06).

1. **Connection (§S1).** Red-green. The crucible skill's § Connection and checkout rule, `crucible-register`,
   Model B's `crucible.toml` comment, the DN, the references' checkout pointers. Modules:
   `tests.test_crucible_project_config`,
   `tests.test_crucible_skill`, `tests.test_client_path_anchoring`, and the readers found.
2. **Python (§S2, §S6, §S8's python half).** Red-green. `generator/stacks/python.toml`, the templates' python
   wording, `sub-agent-procedure.md`'s report-file note, `AGENTS.md`'s JUnit lines, `references/python.md`,
   `crucible-report-python` (retiring `CrucibleReportPythonUnchangedTest`); re-render. Modules include
   `tests.test_coverage_gate`.
3. **Bun and rust (§S3, §S4).** Red-green. `block-direct-bun-test`, `generator/stacks/bun.toml`,
   `generator/stacks/rust.toml`, `block-direct-cargo-test`'s texts, `references/{bun,rust}.md`,
   `crucible-report-{bun,rust}`, `generator/skills/rust-stack/references/orchestration.md`,
   `orchestration-track`'s clippy mention; the templates' known-gaps sentence (with `tests.test_client_run_rule`;
   user, 2026-12-06); re-render, and the re-rendered `generator/agents/python-*` copied into `.pi/agents/`.
4. **Every stack's verbs, the gate procedure and the rest of the bundles (§S5, §S7–§S9).** Red-green. The
   crucible skill's verb guidance, `CLIENT_VERBS` and the flag-checker fixtures, `AGENTS.md`'s gate steps and
   bundle row (with `tests.test_coverage_gate`'s reversed guards and `tests.test_worktree_layout_and_bundles`),
   `crucible-report-{java,arduino}`, `references/{java,arduino}.md`, `CRUCIBLE-HANDOVER.md`, and every
   remaining project name.
5. **The 0.5.0 deltas (§S11; split out at the gap analysis, user 2026-12-06).** Red-green. Each §S11 delta where
   the crucible skill, its references, the bundles and the stack files describe it; `block-direct-mvn-test`
   (with `tests.test_client_path_anchoring`, `tests.test_runner_hooks`, `tests.test_hooks`); the java-stack skill
   and `quarkus.toml` (with `tests.test_stack_reference_material`); `arduino.toml` (with
   `tests.test_generator_role_contract` and `tests.test_pi_agent_definitions`); re-render.
6. **Verify.** VERIFY runs the full suite once, without coverage, with a real `HOME` and an empty one (until
   CR-MDB-083 merges, user 2026-12-06), and checks the reviewed criteria against the installed clients' `--help`.
