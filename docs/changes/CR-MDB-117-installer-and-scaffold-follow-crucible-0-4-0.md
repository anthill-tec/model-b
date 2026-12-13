# CR-MDB-117 — The installer, `init` and the scaffold follow Crucible 0.5.0: no xmlrunner, no default board

**Status:** COMPLETED (plan 270, cycles 343–345; cycle 344 had no failing test by design, AC3's comment being
reviewed, not tested; VERIFY found F1–F5, all fixed by the user's ruling at `21948d0`; pre-merge gate 12,269
results, 0 failed, 1 pending; empty `HOME` 4938 tests, 12 skips, the home left empty; clean runner 4877 tests,
0 failed, 26 skips; coverage 6327/6842, 92.5%; merge approved by the user 2026-12-07). Spec written
2026-12-07 from the gap analysis.

- **Filed** 2026-11-30 by the user's ruling on CR-MDB-108's spec pre-review (findings P1 and P2: the code side of
  the 0.4.0 doc-sync).
- **Retargeted** by the user to Crucible 0.5.0 on 2026-12-06 (Crucible's #1839).
- **Gap analysis** (2026-12-07): the user moved python's `[targets]` table to CR-MDB-099.
- **Pre-review: ran.** It was due because the CR changes the installer and what `init` writes into every python
  project, and the user's ruling was needed. It ran 2026-12-07 (`CR-MDB-117-SPEC-REVIEW`), and its findings P1–P5
  were folded the same day, with the user's rulings on P1 and P3.

**Type:** fix (installer, scaffold, bootstrap skill)
**Priority:** P1 — release 1.0.0, wave 2 (board-authoritative: read `queue`).
**Depends on:** CR-MDB-108 (merged). Off the board: Crucible 0.5.0 installed locally (verified 2026-12-07:
`~/.crucible/crucible-clients.json` version 0.5.0, declaration schema 13).
**Labels:** installer, scaffold, crucible, python
**Points:** 5.

- Filed at 5, raised to 8 on 2026-12-06 for the `[targets]` item, and re-scored to 5 on 2026-12-07 when that item
  moved to CR-MDB-099.
- Dropping the python module probes (P1) removes code rather than adding it, so the score stands.

**Design reference:**

- CR-MDB-108 (the texts this CR's code catches up with);
- Crucible's requests #1520 (CR-CRU-224) and #1613/#1619 (CR-CRU-252/259);
- PRD-model-b-rationalization D7, and §2's tier-3 toolchain (absence "makes ONE stack's agents unable to test");
- DN-multi-harness-deploy-model §D21, its 2026-10-14 amendment:
  - a python project's test interpreter is its own `.venv`;
  - that interpreter is checked at bootstrap, not at install.

## Context

**What Crucible 0.5.0's python client does** (measured 2026-12-07 from `python-crucible.py --help`, `test --help`
and `unit --help`):

- **No xmlrunner.** It runs unittest through its own streamed runner. Under unittest the interpreter "needs only
  the standard library (Python 3.12 or later)". Under pytest "it must have pytest (and coverage.py for
  --coverage)". `coverage.py` is needed only for a coverage run: `regression --coverage`, and `pre-merge-gate`,
  which "always measures coverage".
- **The interpreter** is `$PY_CRUCIBLE_PYTHON`, else `<project>/.venv/bin/python` when it exists, else the
  client's own.
- **No default board.** "Every verb posts to `[client] url`, read from the project's crucible.toml, then the
  install's. The first file that declares a non-empty one wins … A verb that must reach the board refuses when no
  file declares one; the installer writes the install's."

**What Model B does today:**

- **It still requires xmlrunner.** `requirements.PYTHON_VENV_ROUTE` installs `unittest-xml-reporting coverage`.
  - The python stack's toolchain probes are `python3`, plus the `xmlrunner` and `coverage` modules.
  - These carry the same route or probe:
    - `init`'s Setup task (`scaffold._render_setup_section`, built from the tuple);
    - the installer's remediation (`requirements._VENV_ROUTE_HOW`, also built from it);
    - the install guide in five places, mirrored in `pi-package/README.md`;
    - the bootstrap skill's Step 0.7 (`import xmlrunner, coverage`, with the route copied by hand).
- **The module probes judge the wrong interpreter** (pre-review P1).
  - `toolchains._import_verdict` imports each module in the `python3` on `PATH`. The remediation installs into
    the project's `.venv`, so following it never clears the warning.
  - This machine's `install.toml` records `python.coverage = "absent"` (its `/usr/bin/python3` lacks it), while
    Model B's own `.venv` measures coverage at every pre-merge gate.
  - `read_tool_verdicts` then marks the whole python `toolchain` absent in the scaffolded capability contract.
  - Under 0.5.0 a missing `coverage` stops only coverage runs, so it does not meet PRD §2's definition of a
    toolchain.
- **Its `crucible.toml` describes the old board rule.**
  - The file `init` writes (`scaffold.CRUCIBLE_TOML_TEXT`) says: "No [client] table: a client takes [client]
    from the first crucible.toml it finds, so this file keeps the project on the shipped default board".
  - The code comment above it says the same.
  - No default board exists any more.

**Old install records still read.** The `[capabilities]` table of an `install.toml` written before this CR holds
`python.xmlrunner` and `python.coverage` verdicts.

- Every reader builds its keys from `requirements.STACK_TOOLCHAINS`, so a key no probe names is never read. The
  readers are `init` (`read_tool_verdicts`, `_tool_key_states`, the capability contract) and `agents` (which
  reads only the lean-ctx verdict).
- A re-run without `--reinstall` keeps the old table; `--reinstall` rewrites it from fresh probes. No migration of
  `install.toml` is needed.

**Projects already scaffolded keep the stale lines** (pre-review P3): the python Setup task, the capability
contract's python toolchain line and `crucible.toml`'s comment. `agents` never rewrites them. The user ruled on
2026-12-07 that CR-MDB-082's `migrate` refreshes them, per release (PRD D6, 2026-12-07).

**Python's `[targets]` table moved to CR-MDB-099** (user, 2026-12-07). The gap analysis found three things:

- **The installed 0.5.0 client does not read the table.** In a scratch project whose `crucible.toml` declared
  `[targets."unit"]` (`framework = "unittest"`, `start_dir = "tests/unit"`), `unit` still refused with "no unit
  target is declared for this stack".
- **A fresh project has no tiered suite.** The schema's python entry says "a project that declares no suite runs
  one whole-suite discovery". Declaring the whole suite as one tier would report a tier the run did not perform.
- **CR-MDB-099 already owns declaration writing.** It writes test declarations from Crucible's
  `crucible-declaration.schema.json` (DN §D29). Writing the python table by hand here would duplicate that.

## Scope

### §S1 — No xmlrunner; the python interpreter is checked per project only

1. **The venv route installs `coverage` only.** `PYTHON_VENV_ROUTE` becomes `uv venv --python 3.14`, then
   `uv pip install coverage`. `init`'s Setup task follows, since it is built from the route. Its note names both
   coverage runs: `regression --coverage` and `pre-merge-gate`.
2. **The python stack's toolchain is `python3` alone** (user 2026-12-07, P1). `STACK_TOOLCHAINS["python"]`
   drops both module probes. The installer's `stack python:` line and the `python.<probe>` capability keys lose
   `xmlrunner` and `coverage`.

   The `module` probe kind, `toolchains._import_verdict`, the `per-project` `no_install` reason,
   `_VENV_ROUTE_HOW` and the warning's module effect clause then have no user, and they go too. The docstrings of
   `requirements.py` and `toolchains.py` follow.
3. **Bootstrap Step 0.7 is the per-project check.** It resolves the interpreter as before, then checks:
   - that the interpreter is Python 3.12 or later;
   - that `import coverage` succeeds.

   It states that a missing `coverage` stops only coverage runs, and that a missing or too-old interpreter stops
   every run. Its route reads `uv venv --python 3.14`, then `uv pip install coverage`. A project whose
   `crucible.toml` declares `[python] runner = "pytest"` also needs `pytest`. That check is CR-MDB-099's, with
   python's declaration, and is not added here.
4. **The install guide follows, and `pi-package/README.md` is regenerated from it.** It changes in five places:
   - the choosing-stacks note;
   - the pre-flight example line;
   - the `stack <name>:` tool list and its import note;
   - the warnings table's `toolchain` row;
   - the install-offers note.

   The guide says that a python project's interpreter is checked when the orchestrator bootstraps in it.

The raw-runner hook (`block-direct-python-test`) still blocks `python -m xmlrunner`: a direct run of a runner
stays blocked whether or not the client uses it.

### §S2 — No default board

The comment in `CRUCIBLE_TOML_TEXT` says:

- a client reads `[client] url` from the project's `crucible.toml`, then the install's;
- this file has no `[client]` table, so the install's board is used;
- a client refuses when neither file declares one.

The `[gate]` table and its comment stay. The code comment above the constant follows, and so does the assertion
message in `tests.test_crucible_project_config` that names the shipped default.

### §S3 — The guards move with it

These modules pin the old route, the old probes or the old comment:

- `tests.test_installer_stack_selection`;
- `tests.test_init_tool_verdicts`;
- `tests.test_project_tools_setup`;
- `tests.test_project_setup_section`;
- `tests.test_install_guide` and `tests.test_pi_package`;
- `tests.test_bootstrap_shutdown_registry`;
- `tests.test_crucible_project_config`;
- `tests.test_scaffold`;
- any other module that reads a file this CR changes.

The raw-runner modules (`test_raw_runner_guard`, `test_runner_hooks`, `test_suite_hygiene`, `test_client_run_rule`)
keep their `xmlrunner` checks.

Per PRD D6 (2026-12-06):

- A guard on code or data is loosened to the behaviour, never re-pinned to an exact list.
- A guard that pins the prose of a skill or the install guide is removed, not rewritten (pre-review P5). This
  covers:
  - Step 0.7's route checks;
  - the guide's toolchain-row and never-offered detectors;
  - its module-list check.

  `test_pi_package`'s byte match of the README against the guide stays: it tests a generated file, not prose.

## Acceptance criteria

- **AC1 (§S1.1, §S1.2):**
  - the route installs `coverage` and not `unittest-xml-reporting`;
  - the python stack's probes are `python3` only;
  - an installer run for the python stack records no `python.xmlrunner` and no `python.coverage` capability, and
    warns about neither;
  - `init`'s Setup task for a python project names `uv pip install coverage`.
- **AC2 (old records).** Run `init` against an `install.toml` that holds `python.xmlrunner` and
  `python.coverage = "absent"` verdicts:
  - the python toolchain is mapped from `python3` alone, and is present when `python3` is;
  - no `xmlrunner` or `coverage` tool is reported;
  - the run does not fail.
- **AC3 (§S2).** The `crucible.toml` that `init` writes declares no `[client]` table and keeps
  `[gate] skip = ["ci"]`. Its comment is reviewed, not tested (pre-review P2).
- **AC4 (§S1.3, §S1.4) — reviewed, not tested** (PRD D6 2026-12-06: no prose guard):
  - Bootstrap Step 0.7 checks the version and `coverage`, and carries the coverage-only route;
  - the install guide's five places match §S1;
  - `pi-package/README.md` is regenerated and its byte-match module passes.

**Test shape (PRD D6, 2026-12-06):**

- AC1–AC3 are tested through `requirements`, the installer's pre-flight (as `test_installer_stack_selection`
  drives it) and `init`'s output.
- A test asserts what the AC names, never an exact list or a sentence of prose.

## Non-goals

- **Python's `[targets]` table, `[python] runner` and the pytest interpreter check** (user 2026-12-07): CR-MDB-099's
  schema-driven writer. At its gap analysis, Crucible is asked whether 0.5.0's python client reads `[targets]`,
  and what a fresh project should declare.
- **Refreshing an already-scaffolded project** (user 2026-12-07, P3): CR-MDB-082's `migrate` refreshes the
  AGENTS.md sections `init` renders (the Setup section and the capability contract) and `crucible.toml`'s
  generated comment. Its seed records this.
- **`[gate.scope]`:** CR-MDB-115.
- **The DN §D21 and PRD §2 wording that names `xmlrunner`:** amended by a develop chore when this CR merges.

## Cycle plan

| # | Cycle | Kind | Covers |
| --- | --- | --- | --- |
| 1 | No xmlrunner; the interpreter checked per project (§S1) | red-green | AC1, AC2; AC4 at GREEN |
| 2 | No default board (§S2) | red-green | AC3 |
| 3 | Verify | verify | AC1–AC4 |

None of the touched files is cited by line number, so nothing is re-pinned.
