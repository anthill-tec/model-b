# CR-MDB-108 — Crucible 0.4.0 doc-sync: the skills, report bundles, stack files and hooks follow the released clients

**Status:** PENDING — spec drafted 2026-11-30 from the gap analysis and the user's rulings (filed 2026-11-21 on
Crucible's #1622; widened the same day with its #1520 and #1522; gap analysis 2026-11-30: the five
`crucible-report-*` bundles and the crucible skill's references join, the `sys.path` fix splits out to
CR-MDB-116, the gate's explicit coverage flags go). Pre-review: due (13 points; it changes hooks, and the user's
rulings were needed).
**Type:** doc-sync (the released Crucible client surface)
**Priority:** P1 — release 1.0.0, wave 2, the next CR after CR-MDB-095 (board-authoritative: read `queue`).
**Depends on:** none. Crucible 0.4.0 is released and installed (2026-11-21).
**Labels:** crucible, doc-sync, skills, stacks, hooks
**Points:** 13 (the scale's top; the user kept the texts and the generated side in one CR, 2026-11-30).
**Design reference:** PRD-model-b-rationalization D7 (Crucible V2 client contract); DN-multi-harness-deploy-model
§D25 (no project names in what Model B ships, 2026-11-18) and §D26; `skills-src/CRUCIBLE-HANDOVER.md` (the
report bundles are Model B's); Crucible's `CHANGELOG.md` § `[0.4.0] - 2026-11-21` and its requests #1520, #1522, #1613
(CR-CRU-252), #1615 (CR-CRU-222), #1619 (CR-CRU-259..264) and #1622.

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
   declares in `[client] url`, and refuses when neither declares one; never a port. Model B's own
   `crucible.toml` comment ("keeps Model B on the shipped default board") is re-worded: the shipped file
   declares no board. `tests/test_crucible_project_config.py`'s `CONNECTION_STATEMENTS` and its GOOD sample
   move with the text. The skill's "never run a client from a checkout of the Crucible project" rule
   (L110–114; Crucible #1522) loses its premise, since the shipped `crucible.toml` declares no board: it
   becomes "a project runs Crucible's installed clients", which Crucible's own repository, running its own
   checkout against its own board, does not contradict (user, 2026-11-21).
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
   `runs`/`run`; `pre-merge-gate --suites`; `release-notes --release`; the python `[python] runner`; the
   coverage envelope's least-covered files (CR-CRU-193's field names).
6. **xmlrunner has left the python client (Crucible #1520, CR-CRU-224, user 2026-11-21).** A unittest run
   streams its results through the client's own runner, with no `TEST-*.xml` and no `ingest junit:` line.
   The bootstrap skill's Step 0.7 checks `import coverage` only, its remediation installs `coverage` only;
   the python stack file and its templates stop naming xmlrunner, `TEST-*.xml` and JUnit; `AGENTS.md`'s
   interpreter and JUnit lines follow.
7. **The report bundles and the skill's references (user, 2026-11-30).** The five `crucible-report-*`
   bundles (`skills-src/crucible-report-{python,bun,rust,java,arduino}/SKILL.md`) and
   `skills-src/crucible/references/*.md` describe the 0.4.0 clients, each as §S1–§S6 state for its stack, and
   name no project: every example uses a placeholder agent id (`CR-<ACRONYM>-<n>-<cycle>-<ROLE>`) and a
   placeholder crate, module or path (DN §D25). `skills-src/CRUCIBLE-HANDOVER.md` records that the bundles
   were synced to Crucible 0.4.0 by this CR, and the guard that pins the python bundle byte-identical to its
   committed state (`tests/test_coverage_gate.py`) moves with it.
8. **The gate procedure (user, 2026-11-30; CR-CRU-192).** `AGENTS.md`'s pre-merge gate and the crucible
   skill's gate guidance drop the explicit `--cov-source …` (the client reads the project's
   `[tool.coverage.run]`) and the hand-erase of `.coverage*` (the client erases stale data itself);
   `tools/coverage-check.py` still reads the `coverage.lcov` the gate writes.
9. **The verb lists the guards hold** follow the installed clients: `tests/test_skill_bundle_guards.py`'s
   `CLIENT_VERBS` and its flag-checker fixtures (the rust `regression` takes `--cycle`), so the three failures
   above pass.
10. **The guards move with the text:** each cycle runs, beside its own modules, every module that reads a file
   it changes (`grep -l <file> tests/*.py`), and migrates the ones that pin the old wording, the meta guards
   (`tests/test_skill_bundle_guards_meta.py`) included.

## Non-goals

- **Model B's own gate step 1 (`ruff check`) stays a separate step** (user, 2026-11-21): no `[lint]` table in
  Model B's `crucible.toml`.
- **Left to their own CRs:** `--cycle` on every run (CR-MDB-083, #1619 A2); the arduino `CRUCIBLE_STREAM`
  make contract (CR-MDB-084); the go stack (CR-MDB-080); `project-create` (CR-MDB-106); the per-modality test
  tools (CR-MDB-099); the tiers, the pyramid and the orchestrator rules (CR-MDB-109).

## Acceptance criteria

- [ ] **AC1 — connection (§S1).** The crucible skill's § Connection states that a client reaches the board the
      first `crucible.toml` declaring a non-empty `[client] url` names (the project's, then the install's) and
      refuses when neither does, naming no port; the checkout rule reads "a project runs Crucible's installed
      clients"; Model B's own `crucible.toml` comment and the DN state the same; `CONNECTION_STATEMENTS` passes.
- [ ] **AC2 — python (§S2, §S6).** No shipped surface names xmlrunner, `TEST-*.xml` or a JUnit ingest for a
      unittest run; the python material states the streamed runner, the tier dispatch without `-t` (no test module
      edits `sys.path`) and `[python] runner = "pytest"`; bootstrap's Step 0.7 checks `import coverage` and its
      remediation installs `coverage` only; `block-direct-python-test` still blocks `python -m xmlrunner`.
- [ ] **AC3 — bun (§S3).** No shipped surface names `crucible.testScript`, `crucible.reportPath` or
      `crucible.rawReport` except as refused keys; the hook and the bun material name the `crucible.targets`
      entry's `"test": true` marker and its `junit`, `regression` running the marked entry (else `bun test`), and
      `--tests` relative to the package directory.
- [ ] **AC4 — rust (§S4).** The rust material names the gate's `lint` stage (`stage: "lint"`,
      `lint-gate-abort`, `--skip-lint` with `--skip-clippy` its alias), nextest 0.9.130 or later for every run,
      and no `--ignore-run-fail`.
- [ ] **AC5 — every stack's verbs (§S5, §S9).** Where the skills name a client's verbs, they name `lint` and the
      gate's lint stage (`lint-not-declared`), `regression` measuring coverage only with `--coverage`,
      `runs`/`run`, `pre-merge-gate --suites` and `release-notes --release`; `CLIENT_VERBS` matches the installed
      clients and `tests.test_skill_bundle_guards` passes in full.
- [ ] **AC6 — the bundles (§S7).** Each `crucible-report-*` bundle describes its 0.4.0 client as AC2–AC5 state,
      and no shipped skill, bundle, reference or stack file names a project (`office-assistant`, `nai`, or any
      other project's name or path).
- [ ] **AC7 — the gate procedure (§S8).** `AGENTS.md`'s pre-merge gate and the crucible skill's gate guidance
      carry no `--cov-source` and no hand-erase of `.coverage*`, and the coverage check still reads the gate's
      `coverage.lcov`.
- [ ] **AC8 — standing gates.** `ruff check` exits 0; no test module and no skip is added; every module a cycle
      names, and every module reading a file it changes, passes through the client; the generated definitions
      are re-rendered (`generator/build.py --check` clean); VERIFY runs the full suite once, without coverage,
      with a real `HOME` and an empty one, and the empty one stays empty.

## Non-goals (added at the gap analysis)

- **Model B's own `sys.path` edits:** CR-MDB-116.
- **Adopting `--hermetic`** in briefs or the gate: CR-MDB-114's gap analysis.

## Cycle plan

RED commits its failing tests on their own; GREEN makes them pass in the same cycle. Every run carries the
cycle (`--cycle <id>`). Each cycle runs its modules plus every module reading a file it changes, with
`tests.test_suite_hygiene` last.

1. **Connection (§S1).** Red-green. The crucible skill's § Connection and checkout rule, `crucible-register`,
   Model B's `crucible.toml` comment, the DN. Modules: `tests.test_crucible_project_config`,
   `tests.test_crucible_skill`, `tests.test_client_path_anchoring`, and the readers found.
2. **Python (§S2, §S6).** Red-green. `generator/stacks/python.toml`, the templates' python wording, bootstrap's
   Step 0.7, `AGENTS.md`'s interpreter and JUnit lines, `references/python.md`, `crucible-report-python`; re-render.
3. **Bun and rust (§S3, §S4).** Red-green. `block-direct-bun-test`, `generator/stacks/bun.toml`,
   `generator/stacks/rust.toml`, `block-direct-cargo-test`'s texts, `references/{bun,rust}.md`,
   `crucible-report-{bun,rust}`, `orchestration-track`'s clippy mention; re-render.
4. **Every stack's verbs, the gate procedure and the rest of the bundles (§S5, §S7–§S9).** Red-green. The
   crucible skill's verb guidance, `CLIENT_VERBS` and the flag-checker fixtures, `AGENTS.md`'s gate steps,
   `crucible-report-{java,arduino}`, `references/{java,arduino}.md`, `CRUCIBLE-HANDOVER.md`, and every
   remaining project name.
5. **Verify.** VERIFY runs the full suite once, without coverage, with a real `HOME` and an empty one.
