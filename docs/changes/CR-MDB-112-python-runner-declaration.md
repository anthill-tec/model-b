# CR-MDB-112 — The declaration step writes a Python project's test runner and suites

**Status:** COMPLETED (plan 286, cycles 413–416; VERIFY 415 FIX_REQUIRED on F1, fixed with S1–S2 and N2–N5 by the
user's ruling in FIX cycle 416, which also took two close-out fixes: the contract's runner names as plain words, and one
scaffold test's HOME given a declaration schema; editable-install run and pre-merge gate 5637 tests, 14,685 results,
0 failed, 1 pending; empty `HOME` 5628 tests, 17 skips, the home left empty; clean runner 5564 tests, 0 failed, 32
skips; coverage 9040/9723, 93.0%, no drop; merge approved by the user 2026-12-11). Filed 2026-11-21 as a seed, by the user's ruling keeping CR-MDB-099's item 5a: each stack's
declaration gets one small CR when its Crucible release notes arrive, and they arrived with Crucible 0.4.0 (#1622).
Specified 2026-12-10 from the gap analysis, Crucible's answer #1847 and the user's rulings R1–R3, all recorded in
DN-multi-harness-deploy-model §D29.
Pre-review: ran (CR-MDB-112-SPEC-REVIEW, FOLD-FIRST, P1–P10). The user ruled R4 on P1, which makes the suites a
proposal; P2, P6 and P8–P10 are folded; P3–P5 and P7 lapse under R4. The CR touches a contract
(`contracts/crucible-declaration.md`) and another project's surface, since Crucible's python client reads what it
writes, and its gap analysis needed the user's rulings.

**Type:** feature (`init`, `agents`, `migrate`; stack data)
**Priority:** P2 — release 1.0.0, wave 2 (the board is authoritative: read `queue`).
**Points:** 5, re-scored at gap analysis from 3. The added work is runner detection, the suite proposal, the `agents`
check and the three verbs' wiring.
**Depends on:** CR-MDB-099, CR-MDB-110 and CR-MDB-111 (all merged).
**Labels:** scaffold, migrate, crucible, stacks, python

**Design reference:**
- DN-multi-harness-deploy-model §D29, the rulings of 2026-12-10 for CR-MDB-112;
- Crucible #1847 and its CR-CRU-299;
- the installed declaration schema v13 (`stacks.python`);
- the installed python client: its runner resolution, its gate's declared suites and its unittest defaults.

## Context

From Crucible 0.4.0 the python client reads two things from the project's own `crucible.toml`, in its project
directory (`$PY_CRUCIBLE_PROJECT_DIR`, else the git root):

- **`[python] runner`:** `unittest` (the default) or `pytest`. `--runner` overrides it. A `pytest` run probes the
  interpreter, and refuses when pytest cannot be imported.
- **The suites:** each is `[targets."<tier>[/<label>]"]`, where the tier is one of unit, module, integration, e2e or
  bdd.
  - Each entry has `framework` (`unittest` or `pytest`, required), `start_dir` (required) and `pattern` (optional).
  - A framework-less entry and another stack's entry are skipped.

In 0.5.0 only `pre-merge-gate` reads the suites. It runs each one alone under its key's tier, leaves e2e out,
and runs no whole-suite discovery when any suite is declared. "A project that declares no suite runs one whole-suite
discovery", which for unittest is `tests` with `test_*.py`. CR-CRU-299 (Crucible 1.0.0) has the tier verbs read the
entries too.

Crucible's answer #1847: declare a suite only once its directory exists and holds a test. A missing `start_dir`
fails the run, and an empty one fails as `no-tests-discovered`.

Model B's python stack text puts a project's tier directories at `tests/<pkg>/<tier>`. CR-MDB-111 gave Maven the
bare tier keys (`unit`, …) in the same `[targets]` table.

## Rulings (user, 2026-12-10)

- **R1 — the runner.** A project is a pytest project when it has pytest's own configuration at its root, or a
  `conftest.py`. Then the step writes `[python] runner = "pytest"`.
  - Pytest named only as a dependency does not count.
  - A unittest project gets no `[python]` line, because unittest is the client's default.
  - An existing `runner` is never changed.
- **R2 — the suites (amended by R4).** The suites the step finds are `tests/<pkg>/<tier>` directories that hold a
  test.
- **R3 — the keys.** A python suite's key is always `<tier>/<pkg>`, for example `unit/shop`. It never meets Maven's
  bare tier keys, and it covers several packages.
- **R4 — the suites are proposed, never written** (the user's ruling on the pre-review's P1). A declared suite
  changes what the gate runs, and the pre-review found that writing suites can silently drop tests or turn a passing
  gate red:
  - the gate never runs e2e;
  - pytest's own collection settings decide what it collects;
  - unittest discovery needs `__init__.py`;
  - relative imports break when a suite runs on its own.

  So `init` and `migrate` write no suite. When they find one, they give one follow-up proposing the entries, and
  the project adds them by hand.

## Scope

### §S1 — The runner (R1)

1. **The signals.** These count, at the project root:
   - one of the files `pytest.toml`, `.pytest.toml`, `pytest.ini` or `.pytest.ini`;
   - in `pyproject.toml`, a `[tool.pytest]` table, native or with `ini_options`;
   - in `tox.ini`, a `[pytest]` section;
   - in `setup.cfg`, a `[tool:pytest]` section;
   - a `conftest.py` at the root, or directly in `tests/`.

   This is the list pytest 9 itself reads. A configuration file that cannot be read, or does not parse, gives one
   warning naming it, and counts as no signal.
2. **What is written.**
   - With a signal and no existing `[python] runner`, `init` and `migrate` write `runner = "pytest"` in `[python]`,
     creating the table if it is missing and keeping its other keys.
   - Writing it also gives one follow-up: the project's interpreter must import pytest, or the client refuses every
     run.
   - An existing `runner` is never changed, whatever its value, and gives no message.
   - With no signal, nothing is written.
3. **The value comes from the schema.** `pytest` must be among `stacks.python.stack_table.fields.runner.values`.
   If the schema has no python part, the step warns and declares nothing python.

### §S2 — The suite proposal (R2–R4)

1. **The runner the suites use** is the existing `runner` when the file declares one; else `pytest` when §S1 found a
   signal; else `unittest`. Its default test-file names are:
   - for unittest, `test_*.py`;
   - for pytest, `test_*.py` or `*_test.py`.
2. **Detection.** A candidate is each directory `tests/<pkg>/<tier>`, where `<pkg>` is a directory directly under
   `tests/` and `<tier>` one of the schema's python tiers. A candidate is found when it holds, at any depth, a file
   matching the runner's default names.
3. **The proposed entry.**
   - The key is `<tier>/<pkg>` (R3).
   - The entry is `framework = <the runner>` and `start_dir = "tests/<pkg>/<tier>"`.
   - `framework` is checked against the schema's `framework` values. A runner the schema does not list gives a
     warning, and nothing is proposed.
4. **What is proposed.** A found suite is proposed when its key is absent and no existing python entry has its
   `start_dir`.
   - A key held by another stack is not proposed, and the follow-up says why.
   - An existing python entry is never changed.
5. **The follow-up.** Under `init` and `migrate`, when at least one suite is proposed, there is exactly one
   follow-up. It holds the proposed entries as TOML, and says that declaring a suite makes the gate run only the
   declared suites, leaving e2e out.
   - A project where nothing is found, for example a flat `tests/test_*.py`, gets no follow-up.
   - `agents` proposes nothing.
   - No suite is ever written.

### §S3 — The three verbs

1. **`init` and `migrate`** run §S1 and §S2 against the root `crucible.toml`.
   - `migrate` writes only an existing file. A missing one gets the existing missing-file follow-up holding the
     `[python]` table as TOML.
   - `migrate` asks before writing unless `--yes`, as for the other stacks.
2. **`agents`** writes nothing for python. It checks each existing python entry (an entry whose `framework` is
   python's) and `[python] runner` against the schema:
   - the key's tier is among the schema's python tiers, and any label is non-empty;
   - the fields;
   - the runner's value.

   It gives one warning per fault, naming the key or table and what is wrong.
3. **The write discipline** is CR-MDB-099's:
   - every read, check and question comes before the first write;
   - `--dry-run` writes nothing, and lists the planned file in `written`;
   - a refusal or a "no" leaves the file as it was;
   - a `crucible.toml` that does not parse gives one warning naming it, and is listed in `unchanged`;
   - a run with nothing to change lists the file in `unchanged`.
4. **The envelope** carries `declaration` when the stacks include `python`.
5. **The help.** The `agents --help` declaration sentence also names python.

### §S4 — The contract

`contracts/crucible-declaration.md`:

- gains a python paragraph covering the `[python] runner` table, R1's signals, R4's suite proposal and R3's keys;
- drops python from its "not written by this writer" line;
- notes that python skips framework-less entries.

## Acceptance criteria

- **AC1 (§S1, R1): the runner.**
  - Each of these alone makes `init` write exactly `[python]` / `runner = "pytest"`, with one follow-up about the
    interpreter:
    - `pytest.toml`, `.pytest.toml`, `pytest.ini`, `.pytest.ini`;
    - `pyproject.toml` with `[tool.pytest]`, or with `[tool.pytest.ini_options]`;
    - `tox.ini [pytest]`, `setup.cfg [tool:pytest]`;
    - a root `conftest.py`, or `tests/conftest.py`.
  - `tests/shop/conftest.py` alone counts as no signal.
  - A `pyproject.toml` that mentions pytest only as a dependency gives no `[python]` table.
  - An existing `runner = "unittest"` with a `conftest.py` present is left byte for byte, with no message.
  - A `pyproject.toml` that does not parse gives one warning naming it.
  - An existing `[python]` table with another key keeps that key.
- **AC2 (§S2.2–§S2.5, R3, R4): the proposal.**
  - A unittest project with `tests/shop/unit/test_a.py` and `tests/shop/integration/test_b.py` gets no `[targets]`
    written. It gets exactly one follow-up holding `[targets."unit/shop"]` and `[targets."integration/shop"]`, each
    with `framework = "unittest"` and its `start_dir`.
  - A pytest project (`conftest.py`) with `tests/shop/unit/a_test.py` is proposed `framework = "pytest"`.
  - An empty `tests/shop/e2e` is not proposed.
  - Two packages give one proposed entry per package and tier.
  - A flat `tests/test_a.py` project gets no follow-up.
  - An existing `[targets."unit/shop"]`, or a python entry with `start_dir = "tests/shop/unit"`, stops `unit/shop`
    being proposed.
  - With stacks `python,quarkus`, `init` writes Maven's four bare tiers, and proposes python's labelled suites.
  - `agents` proposes nothing.
- **AC3 (§S1.3, §S2.3): the schema decides.**
  - With no python part in the schema, the step gives one warning and declares nothing python.
  - With no schema at all, the verb gives the remediation warning, carries `declaration`, and keeps `ok`.
- **AC4 (§S3.2): `agents`.**
  - It writes nothing for python.
  - An entry with `framework = "pytest"` and no `start_dir` gives one warning naming the key and `start_dir`.
  - A `[targets.regression]` with `framework = "unittest"`, or a `[targets."unit/"]`, gives one warning naming the
    key.
  - `runner = "nose"` gives one warning naming `[python]` and `runner`.
  - A valid file gives no warning, and is listed in `unchanged`.
- **AC5 (§S3.1, §S3.3): `migrate` and the write discipline.**
  - `migrate` asks; a "no" leaves the file unchanged; `--yes` writes without asking.
  - A missing `crucible.toml` is not created, and gets the follow-up holding `[python]` as TOML.
  - `--dry-run` writes nothing, and lists the file in `written`.
  - A `crucible.toml` that does not parse gives one warning, and is listed in `unchanged`.
  - `init` and `agents` never read stdin.
- **AC6 (§S3.4–§S3.5): the envelope and the help.**
  - Each verb's envelope carries `declaration` for a python project.
  - `agents --help` names python in its declaration sentence.
- **AC7 (§S4, reviewed): the contract.** The python paragraph matches the installed schema's python part and R1–R4.
- **AC8 (conformance): Crucible's own check.**
  - A test loads the installed python client through `~/.crucible/crucible-clients.json` (its `python` entry).
  - Its runner reader, without the interpreter probe (`_declared_runner`, or `_resolve_runner` with
    `probe=False`), reads the written `runner`.
  - Its suite reader (`_declared_suites`) accepts every entry the follow-up proposes, once they are added to the
    file, with no refusal.
  - The test skips, naming the manifest, when the manifest, its entry or the file is absent.

## Non-goals

- Writing suites (R4).
- Bootstrap's check that a pytest-declaring project's interpreter has pytest. Bootstrap step 0.7 leaves it to a
  later release; §S1.2's follow-up says it at the moment of writing.
- `pattern`, suite directories outside `tests/<pkg>/<tier>`, and python in sub-projects.
- Tier verbs reading the entries (Crucible's CR-CRU-299).
