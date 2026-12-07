# CR-MDB-117 — The installer, `init` and the scaffold follow Crucible 0.5.0: no xmlrunner, no default board

**Status:** PENDING — spec written 2026-12-07 from the gap analysis. It was filed 2026-11-30 by the user's ruling on
CR-MDB-108's spec pre-review (findings P1 and P2: the code side of the 0.4.0 doc-sync). The user retargeted it to
Crucible 0.5.0 on 2026-12-06 (Crucible's #1839). At the gap analysis (2026-12-07) the user moved python's
`[targets]` table to CR-MDB-099. Pre-review: due — it changes the installer and what `init` writes into every
python project, and the user's ruling was needed.
**Type:** fix (installer, scaffold, bootstrap skill)
**Priority:** P1 — release 1.0.0, wave 2 (board-authoritative: read `queue`).
**Depends on:** CR-MDB-108 (merged). Off the board: Crucible 0.5.0 installed locally (verified 2026-12-07:
`~/.crucible/crucible-clients.json` version 0.5.0, declaration schema 13).
**Labels:** installer, scaffold, crucible, python
**Points:** 5. It was filed at 5, raised to 8 on 2026-12-06 for the `[targets]` item, and re-scored to 5 on
2026-12-07 when that item moved to CR-MDB-099. The CR is one data change, one comment, one skill step, the install
guide and the guards that follow them.
**Design reference:**

- CR-MDB-108 (the texts this CR's code catches up with);
- Crucible's requests #1520 (CR-CRU-224) and #1613/#1619 (CR-CRU-252/259);
- PRD-model-b-rationalization D7;
- DN-multi-harness-deploy-model §D22 (2026-10-14: a python project's test interpreter is its own `.venv`).

## Context

**What Crucible 0.5.0's python client does (measured 2026-12-07 from `python-crucible.py --help`, `test --help` and
`unit --help`):**

- **No xmlrunner.** It runs unittest through its own streamed runner. Under unittest the interpreter "needs only
  the standard library (Python 3.12 or later)". `coverage.py` is needed only for a coverage run: `regression
  --coverage`, and `pre-merge-gate`, which "always measures coverage".
- **No default board.** "Every verb posts to `[client] url`, read from the project's crucible.toml, then the
  install's. The first file that declares a non-empty one wins … A verb that must reach the board refuses when no
  file declares one; the installer writes the install's."

**What Model B does today:**

- **It still requires xmlrunner.** `requirements.PYTHON_VENV_ROUTE` installs `unittest-xml-reporting coverage`.
  The python stack's toolchain probes are `python3`, `xmlrunner` and `coverage`, so the installer reports
  `xmlrunner=absent` for an interpreter that would run the tests. The following carry the same route or probe:
  - `init`'s Setup task (`scaffold._render_setup_section`, built from the tuple);
  - the installer's remediation (`requirements._VENV_ROUTE_HOW`, also built from it);
  - the install guide in four places, mirrored in `pi-package/README.md`;
  - the bootstrap skill's Step 0.7 (`import xmlrunner, coverage`, and the route copied by hand).
- **Its `crucible.toml` describes the old board rule.** The file `init` writes (`scaffold.CRUCIBLE_TOML_TEXT`) says:
  "No [client] table: a client takes [client] from the first crucible.toml it finds, so this file keeps the
  project on the shipped default board". No default board exists any more.

**Old install records still read.** The `[capabilities]` table of an `install.toml` written before this CR holds a
`python.xmlrunner` verdict. `init` builds its verdict keys from `requirements.STACK_TOOLCHAINS` (`scaffold.py`,
`read_tool_verdicts` and `_tool_key_states`), so a key no probe names is never read. No migration is needed.

**Python's `[targets]` table moved to CR-MDB-099** (user, 2026-12-07). Three findings at the gap analysis:

- **The installed 0.5.0 client does not read the table.** In a scratch project whose `crucible.toml` declared
  `[targets."unit"]` (`framework = "unittest"`, `start_dir = "tests/unit"`), `unit` still refused with "no unit
  target is declared for this stack".
- **A fresh project has no tiered suite.** "A project that declares no suite runs one whole-suite discovery" (the
  schema's python entry). Declaring the whole suite as one tier would report a tier the run did not perform.
- **CR-MDB-099 already owns declaration writing.** It writes test declarations from Crucible's
  `crucible-declaration.schema.json` (DN §D29). Writing the python table by hand here would duplicate that.

Neither `agents` nor any other verb writes `crucible.toml` today, and `migrate` is CR-MDB-082.

## Scope

### §S1 — No xmlrunner

1. **The venv route installs `coverage` only.** `PYTHON_VENV_ROUTE` becomes `uv venv --python 3.14`, then
   `uv pip install coverage`. `init`'s Setup task and the installer's remediation follow, since both are built from
   it.
2. **The python stack probes `python3` and `coverage`.** `STACK_TOOLCHAINS["python"]` drops the `xmlrunner`
   module probe, so the installer's `stack python:` line and the `python.<probe>` capability keys lose it.
3. **The `coverage` warning says what is lost.** A `module` probe's warning now says the PATH `python3` cannot
   measure the stack's coverage. It no longer says that interpreter cannot run the stack's tests: under unittest
   it can. This is the line the change makes false. The docstrings of `requirements.py` and `toolchains.py` that
   name `xmlrunner` follow.
4. **Bootstrap Step 0.7 checks `import coverage`.** Its route reads `uv venv --python 3.14`, then
   `uv pip install coverage`. It states that a missing `coverage` stops only coverage runs.
5. **The install guide follows, and `pi-package/README.md` is regenerated from it.** The four places are:
   - the choosing-stacks note;
   - the pre-flight example line;
   - the `stack <name>:` tool list;
   - the warnings table's `toolchain` row and the install-offers note.

The raw-runner hook (`block-direct-python-test`) still blocks `python -m xmlrunner`: a direct run of a runner
stays blocked whether or not the client uses it.

### §S2 — No default board

The comment in `CRUCIBLE_TOML_TEXT` says that a client reads `[client] url` from the project's `crucible.toml`,
then the install's; that the file has no `[client]` table, so the install's board is used; and that a client
refuses when neither file declares one. The `[gate]` table and its comment stay as they are.

### §S3 — The guards move with it

These modules pin the old route, the old probe or the old comment, and change with them:

- `tests.test_installer_stack_selection`;
- `tests.test_init_tool_verdicts`;
- `tests.test_project_tools_setup`;
- `tests.test_project_setup_section`;
- `tests.test_install_guide` and `tests.test_pi_package`;
- `tests.test_bootstrap_shutdown_registry`;
- `tests.test_crucible_project_config`;
- `tests.test_scaffold`;
- any other module that reads a file this CR changes.

Per PRD D6 (2026-12-06), a guard that pins prose or an exact set is loosened to the behaviour, not re-pinned to the
new text.

## Acceptance criteria

- **AC1 (§S1.1, §S1.2).**
  - The route installs `coverage` and not `unittest-xml-reporting`.
  - The python stack's probes include `python3` and `coverage` and not `xmlrunner`.
  - An installer run for the python stack records no `python.xmlrunner` capability.
  - `init`'s Setup task for a python project names `uv pip install coverage`.
- **AC2 (§S1.3).** An absent `coverage` warns, and the warning says the PATH `python3` cannot measure coverage,
  not that it cannot run the tests. A test checks that it does not say it cannot run the tests.
- **AC3 (old records).** `init` against an `install.toml` that holds a `python.xmlrunner` verdict:
  - maps the python toolchain from `python3` and `coverage` alone;
  - reports no `xmlrunner` tool;
  - does not fail.
- **AC4 (§S2).** The `crucible.toml` that `init` writes:
  - declares no `[client]` table;
  - keeps `[gate] skip = ["ci"]`;
  - does not claim a shipped default board. A test checks that it does not say "default board".

  The rest of the wording is reviewed, not tested.
- **AC5 (§S1.4, §S1.5) — reviewed, not tested** (PRD D6 2026-12-06: no prose guard).
  - Bootstrap Step 0.7 and the install guide carry the coverage-only route and probe.
  - `pi-package/README.md` matches the guide, and its own module passes.

**Test shape (PRD D6, 2026-12-06):**

- AC1–AC4 are tested through `requirements`, the installer's pre-flight (as `test_installer_stack_selection` drives
  it) and `init`'s output.
- A test asserts what the AC names, never an exact list or a copied sentence.

## Non-goals

- **Python's `[targets]` table and `[python] runner`** (user 2026-12-07). They belong to CR-MDB-099's
  schema-driven writer. At its gap analysis, Crucible is asked whether 0.5.0's python client reads `[targets]`,
  and what a fresh project should declare.
- **`[gate.scope]`:** CR-MDB-115.
- **`migrate`:** CR-MDB-082.
- **The DN §D22 and PRD §2 wording that names `xmlrunner`:** amended by a develop chore when this CR merges.

## Cycle plan

| # | Cycle | Kind | Covers |
| --- | --- | --- | --- |
| 1 | No xmlrunner (§S1) | red-green | AC1, AC2, AC3; AC5 at GREEN |
| 2 | No default board (§S2) | red-green | AC4 |
| 3 | Verify | verify | AC1–AC5 |

None of the touched files is cited by line number, so nothing is re-pinned.
