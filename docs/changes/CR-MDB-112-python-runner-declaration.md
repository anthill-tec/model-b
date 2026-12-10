# CR-MDB-112 — The declaration step writes a Python project's test runner and suites

**Status:** PENDING. Filed 2026-11-21 as a seed, by the user's ruling keeping CR-MDB-099's item 5a: each stack's
declaration gets one small CR when its Crucible release notes arrive, and they arrived with Crucible 0.4.0 (#1622).
Specified 2026-12-10 from the gap analysis, Crucible's answer #1847 and the user's rulings R1–R3, all recorded in
DN-multi-harness-deploy-model §D29.
Pre-review: due. The CR touches a contract (`contracts/crucible-declaration.md`) and another project's surface,
since Crucible's python client reads what it writes; and its gap analysis needed the user's rulings.

**Type:** feature (`init`, `agents`, `migrate`; stack data)
**Priority:** P2 — release 1.0.0, wave 2 (the board is authoritative: read `queue`).
**Points:** 5, re-scored at gap analysis from 3, for suite detection, the check for tests left out and the three
verbs' wiring.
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

- **R1 — the runner.** A project counts as a pytest project when one of these holds:
  - it has a `pytest.ini`;
  - it has a `[tool.pytest.ini_options]` table in `pyproject.toml`, a `[tool:pytest]` section in `setup.cfg`, or a
    `[pytest]` section in `tox.ini`;
  - it has a `conftest.py` at the root or under `tests/`.

  Then the step writes `[python] runner = "pytest"`. Pytest named only as a dependency does not count. A unittest
  project gets no `[python]` line, because unittest is the client's default. An existing `runner` is never changed.
- **R2 — the suites.** Each `tests/<pkg>/<tier>` directory that holds a test is declared, but only when no test file
  would be left out of the gate by declaring it. Otherwise the step gives a follow-up proposing the entries.
- **R3 — the keys.** A python suite's key is always `<tier>/<pkg>` (e.g. `unit/shop`). It never meets Maven's bare
  tier keys, and it covers several packages.

## Scope

### §S1 — The runner (R1)

1. **The signals.** The pytest signals are exactly those R1 lists, read from the project root.
   - A configuration file that cannot be read, or does not parse, gives one warning naming it, and counts as no
     signal.
   - A `pyproject.toml` read only for this purpose follows the same rule.
2. **What is written.**
   - With a signal and no existing `[python] runner`, `init` and `migrate` write `runner = "pytest"` in
     `[python]`. They create the table if it is missing, and keep its other keys.
   - An existing `runner` is never changed, whatever its value, and gives no message.
   - With no signal, nothing is written.
3. **The value comes from the schema.** `pytest` must be among `stacks.python.stack_table.fields.runner.values`.
   If the schema has no python part, the step gives a warning and declares nothing python.

### §S2 — The suites (R2, R3)

1. **The runner the suites use** is the existing `runner` when the file declares one, else `pytest` when §S1 found a
   signal, else `unittest`. Its default test-file names are:
   - for unittest, `test_*.py`;
   - for pytest, `test_*.py` or `*_test.py`.
2. **Detection.** A candidate is each directory `tests/<pkg>/<tier>`, where `<pkg>` is a directory directly under
   `tests/` and `<tier>` is one of the schema's python tiers. A candidate is detected when it holds, at any depth, a
   file matching the runner's default names.
3. **The entry.**
   - The key is `<tier>/<pkg>` (R3), and the entry is `framework = <the runner>` and
     `start_dir = "tests/<pkg>/<tier>"`.
   - `pattern` is not written, so the runner's own is used.
   - The step takes the framework value from the schema's `framework` values. A runner value the schema does not
     list gives a warning, and no suites are declared.
4. **Tests left out (R2).** A test file is left out when it matches the runner's default names, lies in the
   whole-suite discovery's reach, and is in no declared or detected suite's `start_dir`. The reach is:
   - for unittest, the tree under `tests/`;
   - for pytest, the whole project tree. Hidden directories, `.venv`, `venv`, `node_modules`, `build`, `dist`,
     `target` and `site-packages` are not walked.

   When any test file is left out, no suite is added. Instead there is one follow-up that:
   - names how many files would be left out, and up to three of them;
   - holds the detected entries as TOML, to add by hand once those tests sit in tier directories.
5. **What is added.** A detected suite is added only when its key is absent and no existing python entry already has
   its `start_dir`.
   - A key that holds another stack's entry is left, with one follow-up naming the key and the stack.
   - An existing python entry is never changed.

### §S3 — The three verbs

1. **`init` and `migrate`** run §S1 and §S2 into the root `crucible.toml`.
   - `migrate` writes only an existing file. A missing one gets the existing missing-file follow-up holding the
     declaration as TOML.
   - `migrate` asks before writing unless `--yes`, as for the other stacks.
2. **`agents`** adds nothing, and has no old shape to upgrade.
   - It checks each existing python entry (by its framework) and `[python] runner` against the schema.
   - It gives one warning per fault, naming the key or table and the field.
   - It writes nothing.
3. **The write discipline** is CR-MDB-099's:
   - every read, check and question comes before the first write;
   - `--dry-run` writes nothing, and lists the planned file in `written`;
   - a refusal or a "no" leaves the file;
   - a `crucible.toml` that does not parse gives one warning naming it, and is listed in `unchanged`;
   - a run with nothing to change lists the file in `unchanged`.
4. **The envelope** carries `declaration` when the stacks include `python`.
5. **The help.** The `agents --help` declaration sentence also names python.

### §S4 — The contract

`contracts/crucible-declaration.md`:

- gains a python paragraph covering the `[python] runner` table and R1's signals, the suite entries, R2's
  left-out rule and R3's keys;
- drops python from its "not written by this writer" line;
- notes that python skips framework-less entries.

## Acceptance criteria

- **AC1 (§S1, R1): the runner.**
  - Each of the six signals alone makes `init` write exactly `[python]` / `runner = "pytest"`.
  - A project whose only pytest mention is a dependency in `pyproject.toml` gets no `[python]` table.
  - An existing `runner = "unittest"` with a `conftest.py` present is left byte for byte, with no message.
  - A `pyproject.toml` that does not parse gives one warning naming it.
  - An existing `[python]` table with another key keeps that key.
- **AC2 (§S2.2–§S2.3, R3): the suites.**
  - A unittest project with `tests/shop/unit/test_a.py` and `tests/shop/integration/test_b.py` gets exactly two
    entries:
    - `[targets."unit/shop"]`, with `framework = "unittest"` and `start_dir = "tests/shop/unit"`;
    - `[targets."integration/shop"]`, likewise.
  - A pytest project (`conftest.py`) with `tests/shop/unit/a_test.py` gets `framework = "pytest"`.
  - An empty `tests/shop/e2e` gets no entry.
  - Two packages give one entry per package and tier.
- **AC3 (§S2.4, R2): tests left out.**
  - A unittest project that also has `tests/test_misc.py` gets no suites, and one follow-up naming one left-out
    file and holding the two entries.
  - The same file at the project root (outside `tests/`) does not block a unittest project, but does block a
    pytest one.
  - A test file under `.venv` or `node_modules` blocks neither.
- **AC4 (§S2.5): existing entries.**
  - An existing `[targets."unit/shop"]` is left byte for byte.
  - An existing python entry with `start_dir = "tests/shop/unit"` under another key stops `unit/shop` being added.
  - A key holding Maven's entry is left, with one follow-up naming it and maven.
  - With stacks `python,quarkus`, `init` writes Maven's four bare tiers and python's labelled suites in one file.
- **AC5 (§S1.3, §S2.3): the schema decides.**
  - With no python part in the schema, the step gives one warning and declares nothing python.
  - With no schema at all, the verb gives the remediation warning, carries `declaration`, and keeps `ok`.
- **AC6 (§S3.2): `agents`.**
  - It writes nothing for python.
  - An entry with `framework = "pytest"` and no `start_dir` gives one warning naming the key and `start_dir`.
  - `runner = "nose"` gives one warning naming `[python]` and `runner`.
  - A valid file gives no warning, and is listed in `unchanged`.
- **AC7 (§S3.1, §S3.3): `migrate` and the write discipline.**
  - `migrate` asks, a "no" leaves the file unchanged, and `--yes` writes without asking.
  - A missing `crucible.toml` is not created, and gets the follow-up holding the declaration as TOML.
  - `--dry-run` writes nothing, and lists the file in `written`.
  - A `crucible.toml` that does not parse gives one warning, and is listed in `unchanged`.
  - `init` and `agents` never read stdin.
- **AC8 (§S3.4–§S3.5): the envelope and the help.**
  - Each verb's envelope carries `declaration` for a python project.
  - `agents --help` names python in its declaration sentence.
- **AC9 (§S4, reviewed): the contract.** The python paragraph matches the installed schema's python part and R1–R3.
- **AC10 (conformance): Crucible's own check.**
  - A test loads the installed python client through `~/.crucible/crucible-clients.json` (its `python` entry).
  - For a project the step declared, the client's own suite reader accepts every written entry with no refusal,
    and its runner resolution reads the written `runner`.
  - The test skips, naming the manifest, when the manifest, its entry or the file is absent.

## Non-goals

- The bootstrap's check that a pytest-declaring project's interpreter has pytest. Bootstrap step 0.7 leaves it to a
  later release.
- `pattern`, which is never written; suite directories outside `tests/<pkg>/<tier>`; python in sub-projects.
- Tier verbs reading the entries, which is Crucible's CR-CRU-299.
