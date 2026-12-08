# CR-MDB-084 — The arduino stack is general to every Arduino project, and an Arduino project's version is a release source

**Status:** COMPLETED (plan 278, cycles 377–380; VERIFY 379 found F1–F4 and three nits, all fixed by the user's
ruling in FIX cycle 380; editable-install run 5092 tests, 0 failed, 1 skip; pre-merge gate 5092 tests, 13,787 results,
0 failed, 1 pending; empty `HOME` 5092 tests, 13 skips, the home left empty; clean runner 5029 tests, 0 failed, 28
skips; coverage 7115/7697, 92.4%, no drop; merge approved by the user 2026-12-09). Filed 2026-10-28 as a seed; specified 2026-12-08 from the gap analysis, with the user's rulings
R1–R3. Pre-review: ran — 8 points, and the gap analysis needed the user's rulings. Its P1–P9 are folded
(2026-12-08); P9, a conflict with DN §D21, is ruling R4.
**Type:** refactor + feature (generated stack file, agent definitions, the release workflow's version sources)
**Priority:** P1 — release 1.0.0, wave 2 (moved from 1.1.0 by the user, 2026-10-30; board-authoritative: read
`queue`).
**Points:** 8 (re-scored at gap analysis from 2: item 7 joins, ruling R3).
**Depends on:** none (board-authoritative: read `queue`, not this line). CR-MDB-083 later sets which rung of the
test-scope ladder each arduino role runs; CR-MDB-099's later arduino CR writes the `[targets]` declaration.
**Labels:** stacks, arduino, generator, generality, release, workflows
**Design reference:** DN-multi-harness-deploy-model §D25 (amended 2026-11-18: no stack names the project it was
written from; amended 2026-12-08 with R1 and R2) and §D21 (amended 2026-12-08 with R4); CR-MDB-079 (the same correction for bun); CR-MDB-068 §S1 and
CR-MDB-071 §S1 (the release-target grammar and the versioned targets); P1 Extractor Fan Controller's
request #1564 §2–§3.

## Context

`generator/stacks/arduino.toml` was written for one firmware project, and every Arduino project that adopts
Model B renders its text into its four agent definitions:

- its directory, as `--project-dir sheetal-firmware` in `test_command`, `register_command` and every gate;
- its change requests (`CR-SHE-007` and others), its design documents, its display library (`Arduino_GFX`) and
  colour constants (`RGB565_*`);
- its board, as `--fqbn arduino:renesas_uno:minima` in raw `arduino-cli compile` lines;
- its name, in `display_name` ("Arduino firmware (Sheetal)") and the VERIFY description.

A second Arduino project (P1 Extractor Fan Controller, #1564) overrides the directory, the board and the test layout
in every brief. It also has no way to have its release tag checked against its firmware version: the release
workflow's version sources are pypi, npm, crates and maven only.

### Measured at gap analysis (2026-12-08)

- **The installed `arduino-crucible.py` (Crucible 0.5.0):**
  - It resolves the project directory as `--project-dir`, then `$ARDUINO_CRUCIBLE_PROJECT_DIR`, then the cwd. The
    directory must hold `.env`; the tiers run in `tests/native` (`unit`), `tests/sim` (`integration`) and
    `tests/hil` (`e2e`), and `--dir` names another test directory.
  - It reads the board and the CLI **only from the process environment**: `ARDUINO_FQBN` (default
    `arduino:renesas_uno:minima`) and `ARDUINO_CLI` (default the Arduino IDE's bundled CLI path). From the project's
    `.env` it reads only `CRUCIBLE_PROJECT_KEY`.
  - `check` and `compile` run `arduino-cli compile --fqbn <FQBN> --build-path <dir>/build <dir>` themselves.
  - The verbs: `register`, `unregister`, `test`, `unit` (with `--tests <stem>…` and `--name <fragment>,…`),
    `module`, `integration`, `e2e`, `regression` (`--dir`, `--coverage`), `check`, `compile`, `pre-merge-gate`,
    plus the board verbs. The stack file's "no per-test filter" premise is false against it.
- **Model B's `init`** writes `.envrc` (`dotenv`) beside each `.env`, and its Setup section asks for direnv
  (CR-MDB-047), so a key in a project's root `.env` reaches the client's environment.
- **Crucible client config already lives in `.env` outside Model B's registry:** `NOT_REGISTRY_KEYS` lists the mvn
  client's `CRUCIBLE_MAVEN_DIR` and others as "Crucible's contract".
- **P1 Fan's** `.env` files hold no `ARDUINO_*` key today; its firmware directory holds no sources yet.
- **The project's name and specifics appear only in** `generator/stacks/arduino.toml` and the four rendered
  `generator/agents/arduino-*-agent.md`. No skill, template, hook, script or package module names it. In the
  tests, `test_harness_neutral_skills` pins `sheetal-firmware/AGENTS.md` in `arduino.toml`; the ambient tests and
  `test_client_run_rule` use the directory name only as fixture data; the generality guard's flagged terms list it
  to forbid it.
- **`STACK_GENERALITY_EXCEPTIONS`** = `{"arduino": "CR-MDB-084", "quarkus": "CR-MDB-087"}`; the guard is
  data-driven, so removing one entry leaves the other's checks intact.
- **The release workflow** (`modelb_axi/workflows.py`): a target is `name` or `name:<dir>`; `_VERSIONED` names the
  targets whose version `stamp_version.py check <tag>` compares in `create-release` and `stamp` checks in the
  rehearsal; every parsed target renders a `setup-`, a `rehearse-` and a `publish-<name>.yml` part. `release-check`
  reads each versioned target through the project's rendered `stamp_version.py read`.
- **Baseline** (36 modules that read the stack, the definitions, the release targets or the release check):
  2165 tests, 6022 results, 0 failed (`/tmp/mdb084/base.out`).

### Rulings (user, 2026-12-08)

- **R1 — the board, the CLI and the directory come from the client's own environment keys.** The stack names
  `ARDUINO_FQBN`, `ARDUINO_CLI` and `ARDUINO_CRUCIBLE_PROJECT_DIR`; a project sets them in its root `.env`, which
  direnv loads. They are Crucible client configuration, not Model B registry keys: no schema row, nothing asked at
  `init`. `init` adds a Setup task for an arduino project.
- **R2 — an Arduino version source is `arduino:<file>:<MACRO>`.** A versioned target that publishes nothing and is
  never stamped, like `crates` and `maven-central`'s rehearsal: the tag check compares it, `read` prints it and
  `release-check` reports it.
- **R3 — one CR at 8 points**, item 7 included; two red-green cycles and VERIFY.
- **R4 (pre-review P9) — DN §D21 is amended:** a client's own toolchain and project-directory keys, set in the
  project's `.env` and loaded by direnv, may be named by a stack and by `init`'s Setup section. The board's
  address and every other connection setting stay out of the environment.

## Scope

### §S1 — The stack file holds only what holds for every Arduino project

`generator/stacks/arduino.toml` is rewritten so that:

1. `display_name` is `Arduino firmware`; `test_command`, `register_command` and every gate carry no
   `--project-dir` literal. The stack says once how the client finds the project directory (`--project-dir`,
   then `ARDUINO_CRUCIBLE_PROJECT_DIR`, then the cwd: the directory holding `.env` and `tests/native/`), and that
   a run in a worktree passes `--project-dir <absolute path of that directory in the worktree>` (multi-track
   only, as rust's line says). The client refuses a directory without a `.env`, so a firmware directory below
   the root is a declared sub-project with its own `.env`.
2. The board and the CLI come from `ARDUINO_FQBN` and `ARDUINO_CLI` in the project's `.env`; the compile gate is
   the client's `check`/`compile` verb. No line names a board, an FQBN or a raw `arduino-cli compile` command.
   The stack says the client's own defaults fit no project in particular, so both keys are set.
3. The test layout is the client's: `tests/native` (`unit`), `tests/sim` (`integration`), `tests/hil` (`e2e`),
   another directory through `--dir`. A host mock tier (for example ArduinoFake, a general Arduino mocking library)
   is named only as an example of `--dir`. The general build contract is the client's `make` contract: it runs
   `make junit`, or a declared `junit-<tier>` target, in the test directory, and hands it `TESTS`, `TEST_NAME`,
   `REPORTS_DIR` and `COVERAGE_DIR` (the Makefile declares `TESTS ?=`, and builds its Unity binaries to take
   `-f`, for `--name`). `tests/native` and `arduino-crucible.py` stay together in one list item (the kept check,
   item 6).
4. Every verb and flag the stack names exists in the installed client (§Measured). Its verbs are the ones it
   offers; no line claims a limit the client lacks (the "no per-test filter" premise goes). Which rung of the
   test-scope ladder each role runs is unchanged here: CR-MDB-083 moves GREEN and FIX to `--tests`.
5. The general firmware gotchas stay (verify the exact part before a register-level driver; hardware identity is
   the first bring-up gate; the native host build and the target build both stay green). Every line that holds
   for one project only goes, and goes nowhere: its CR ids, design documents, display library, colour constants,
   simulator documents, directory and name, and its own test harness (its `MODULES` list, its
   `test_framework.h` with `TEST`/`CHECK`, its `mock/Arduino.h` and its L0–L4 layering) (DN §D25).
6. The checks over the stack file are kept: `test_client_run_rule`'s arduino check (`tests/native` and
   `arduino-crucible.py` named together in one list item; no `make junit` and no "via `make`"),
   `ArduinoMovesTest`'s "Hardware drivers" gotcha in GREEN and FIX, `allowed_list_findings` (no runner span such
   as `make` in an ALLOWED list) and `ReleasedClientPathS8Test` (every command key names
   `~/.crucible/clients/arduino-crucible.py`).

### §S2 — The guards

1. `STACK_GENERALITY_EXCEPTIONS` loses its `arduino` entry, so the generality guard runs over `arduino.toml`.
2. The guard's flagged terms (`STACK_GENERALITY_TERMS["*"]`) gain this project's specifics that "Sheetal" and
   the existing `CR-SHE-` substring do not already catch: `Arduino_GFX`, `RGB565`, `renesas_uno`,
   `PRD-arduino-test-stack`, `PRD-wokwi-simulation`, each a `WORD` entry. The guard's own bite tests still pass;
   `test_the_terms_are_the_specs`' count for `"*"` moves from 10 to 15 (its keys stay `["*", "bun"]`). (As at
   CR-MDB-079, the term list names the terms in order to forbid them.)
3. `test_harness_neutral_skills`' `test_arduino_stack_names_agents_md_at_both_sheetal_levels` is removed with a
   `# MIGRATED at CR-MDB-084` note: the stack no longer names one project's layout. Its `CLAUDE.md` half is
   already covered by `ClaudeMdGateTest.test_zero_claude_md_in_the_shipped_surfaces`, which scans `generator/`.
4. Fixture data that merely uses the directory name (`test_ambient_*`, `test_client_run_rule`'s checker fixtures)
   is left as it is: it is test input, not a stack, skill, template or definition.

### §S3 — The client's environment keys are documented, not registered

1. `NOT_REGISTRY_KEYS` (in `tests/test_project_registry_schema.py`) gains `ARDUINO_FQBN`, `ARDUINO_CLI` and
   `ARDUINO_CRUCIBLE_PROJECT_DIR` under "Crucible client configuration", each described as the arduino client's
   config, Crucible's contract.
2. `modelb_axi/project_schema.toml` is unchanged.
3. The arduino stack skill (`generator/skills/arduino-stack`, its `SKILL.md` or `references/orchestration.md`) names
   the three keys on the `.env` line, as the rust and java stack skills name `RUST_CRUCIBLE_PROJECT_DIR` and
   `MVN_CRUCIBLE_PROJECT_DIR`: the registry gate (`RegistryKeysDeclaredGateTest`) reads only its gate roots, which
   include `generator/skills` and not `generator/stacks`, so an allowlisted key must be named there (found at RED,
   2026-12-08).

### §S4 — `init` tells an arduino project to set them

1. An arduino project's `AGENTS.md` Setup section gains one task, directly after the direnv task and before the
   git flow task. Its exact line (asserted byte for byte):

   ```text
   - [ ] Set the arduino client's keys in the root `.env`: `ARDUINO_FQBN`, the board's FQBN (`arduino-cli board listall` prints them), and `ARDUINO_CLI`, the `arduino-cli` command (`arduino-cli` when it is on `PATH`); when the firmware is not at the root, also `ARDUINO_CRUCIBLE_PROJECT_DIR`, the firmware's directory relative to the root, which must be a declared sub-project holding its own `.env`; restart Pi after changing `.env`
   ```

   It names no board.
2. A project without the arduino stack gets no such task.
3. The rendered definitions are re-rendered (`generator/build.py build`); an Arduino project takes them with
   `modelb-axi agents`. The project is not told (DN §D25): this CR has no cross-project step, beyond the 1.0.0
   notice that already lists P1's items.

### §S5 — The `arduino` version source in `stamp_version.py`

`workflows-src/stamp_version.py` gains the target `arduino:<file>:<MACRO>`:

1. Its version source is the one line of `<file>` (relative to the repository root) matching
   `#define <MACRO> "X…"`: optional leading blanks, optional blanks after `#`, one or more blanks between the
   parts, any run of trailing `/* … */` comments optionally ending in one `//` comment, LF or CRLF. A leading
   UTF-8 byte-order mark is ignored (nothing is ever written back). The version is the quoted text (VERIFY F3, F4,
   2026-12-08).
2. **Refusals**, each one stderr line naming the file, exit 1, nothing written:
   - a malformed arduino target (`arduino:<file>` with no macro, an empty file, a macro that is not a C
     identifier): the existing `target … is not <forms>` line, the forms naming `arduino:<file>:<MACRO>`. The
     macro is what follows the last `:`; a file may hold no `:`, so the split is unambiguous;
   - the file is missing or unreadable;
   - no such line;
   - more than one such line;
   - the macro is defined without a double-quoted string (for example a number or another macro);
   - (as for every source) a version other than the ref's or the tag.
3. It is never stamped: `stamp` checks it against the ref and leaves the file byte for byte unchanged, as for
   `crates` and `maven-central`.
4. `read arduino:<file>:<MACRO>` prints the target exactly as given, a tab, and the version.
5. The module docstring's target list, forms and refusals name it. The tracked rendered copy
   `.github/scripts/stamp_version.py` is kept in step (rendered in a sandbox and copied, never by running
   `release-workflow` on the repository).

### §S6 — The target in `RELEASE_TARGETS`, the rendered workflow and `release-check`

1. `workflows.RELEASE_TARGETS` gains `arduino`, after `maven-central` and before `github-assets`.
2. `parse_target` accepts `arduino:<file>:<MACRO>` and returns `("arduino", "<normalised file>:<MACRO>")`, so
   every consumer that builds `f"{name}:{directory}"` works unchanged. The file is normalised as a dir is
   (`./fw/v.h` → `fw/v.h`). It refuses, naming the bad part:
   - `arduino` alone or `arduino:<file>` (no macro);
   - a `<file>` breaking the existing dir rules (characters outside `[A-Za-z0-9._/-]`, absolute, `..`, blank),
     or naming no file (`.`, ending in `/`, or a last part of `.` such as `fw/.`);
   - a `<MACRO>` that is not a C identifier (`[A-Za-z_][A-Za-z0-9_]*`).
   A project has at most one arduino source: a second is refused by the existing "names the release target
   arduino twice" check. The `init` validation (`release_targets_csv`) and every verb taking `RELEASE_TARGETS`
   follow from it.
3. `arduino` is versioned and publishes nothing:
   - it joins the `check "$TAG"` and the rehearsal's `stamp` target lists, in its canonical form;
   - it renders no setup item, no rehearsal step and no publish job;
   - the header's "and the guarded publishes" appears only when a publishing target is declared, so a project
     whose only target is `arduino` gets the header without it;
   - `init` writes no release setup task for it (`release_setup_tasks` skips it rather than indexing
     `_RELEASE_TARGET_TASKS`).
4. `release-check` reports `version arduino:<file>:<MACRO>` like every versioned target, through the project's
   rendered `stamp_version.py read`.
5. The texts naming the target forms name it: `cli.py`'s `RELEASE_TARGETS` help, `project_schema.toml`'s
   `RELEASE_TARGETS` description, `docs/install-guide.md` (with `pi-package/README.md` regenerated) and
   `git-workflow`'s release section. The install guide's `--release-targets` sentence names the form (the guide
   has no targets table; corrected at RED, 2026-12-08), and `git-workflow`'s targets and version-form tables each
   gain an `arduino` row: rehearsal "the tag check only", publish "none", environment
   and secret "none", version "never stamped". Shipped texts name no project and no CR id.

## Acceptance criteria

- **AC1 (§S1, §S2):** the generality guard runs over every stack file but `quarkus.toml` and finds nothing in
  `arduino.toml` or the four arduino definitions, with the new flagged terms. In the whole text of
  `arduino.toml` and of the four definitions: no `--project-dir` followed by anything but a `<…>` placeholder,
  no FQBN (a `<vendor>:<arch>:<board>` triple of three literal identifiers) and no `arduino-cli compile`. Each
  verb and flag they name exists in the installed client's `--help`.
- **AC2 (§S3, §S4):** `init --stacks arduino` writes the exact §S4.1 task after the direnv task; `init --stacks
  python` does not. The three keys are listed in `NOT_REGISTRY_KEYS`.
- **AC3 (§S5):** `stamp_version.py` reads, checks and never stamps an `arduino` source, including CRLF, a trailing
  comment and leading blanks; each §S5.2 refusal exits 1 with its one line, writing nothing.
- **AC4 (§S6):** `parse_target` accepts the form and refuses each §S6.2 case. A render with `arduino:<file>:<M>`
  puts it in `check` and `stamp` exactly as declared, with no arduino setup, rehearsal or publish part; an
  arduino-only render has no "guarded publishes". `release-check` reports its version.
- **AC5:** `generator/build.py --check` is clean; the rendered `.github/scripts/stamp_version.py` equals its
  source's render.
- **Reviewed, not tested:** §S1.5's choice of which gotchas are general; the prose of the Setup task and the
  install guide beyond the asserted text.

## Non-goals

- Which test-scope rung each arduino role runs (CR-MDB-083).
- The arduino `[targets."tests/native/junit"]` declaration in `crucible.toml` (CR-MDB-099's later arduino CR).
- `migrate` re-rendering an existing project's definitions or Setup section (CR-MDB-082).
- Stamping a dev version into the firmware header for the rehearsal.
- A worktree's copy of a firmware sub-project's `.env`: `worktree-flow.py` copies only the root `.env`, and worktrees
  are multi-track only (CR-MDB-100).
- Reading `ARDUINO_*` from the project's `.env` inside the client: the client's own contract (Crucible).
- The electronics stack (CR-MDB-102).

## Cycle plan

1. **red-green — "The stack general to every Arduino project (§S1–§S4)":** RED: the guard's exception removal and
   terms, the definitions' no-literal and verb-surface checks, the Setup task, the three keys; the §S2.3 migration.
   GREEN: `arduino.toml`, the re-render, `NOT_REGISTRY_KEYS`, the Setup task.
2. **red-green — "The arduino version source (§S5–§S6)":** RED: `stamp_version.py`'s reader and refusals, the
   target grammar, the render, `release-check`. RED also migrates in place the tests that pin the target list or
   assume a publishing target: `test_workflow_render.RELEASE_TARGET_ORDER`, `test_release_targets.SUPPORTED`,
   `test_install_guide`'s `TARGET_COLUMNS` and `RELEASE_TARGET_FORMS` (whose `partition("[")` cannot read the
   arduino form), `test_workflow_scripts.VERSION_SOURCE_FORMS`, and `test_rendered_release_workflow`'s
   `parse_target`, `VERSIONED_NAMES` and `expected_jobs`. GREEN: `stamp_version.py` and its tracked copy, `workflows.py`, the
   help and description texts, the install guide and the regenerated README, `git-workflow`.
3. **verify.**
