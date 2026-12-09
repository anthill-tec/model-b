# CR-MDB-099 — Every project verb declares the project's test tools to Crucible, per modality

**Status:** PENDING. This CR was filed as a seed on 2026-11-04 by the user's rulings (DN §D29; the user's suggestion
relayed by Crucible #1528), widened on 2026-11-08 (Crucible #1546, DN §D29 amendment) and on 2026-12-07 (python's
`[targets]` table, from CR-MDB-117's gap analysis). It was specified on 2026-12-09 from the gap analysis and the
user's rulings R1–R4 below; R4 moves python's table to CR-MDB-112. Pre-review: due — the CR adds a contract and is
8 points or more.
**Type:** feature (`init`, `agents`, `migrate`; a new contract)
**Points:** 13 (unchanged at gap analysis; R4).
**Depends on:** CR-MDB-082 (merged). Off the board: Crucible's declaration schema, installed with Crucible 0.5.0
(schema version 13). The board is authoritative: read `queue`, not this line.
**Labels:** scaffold, migrate, crucible, stacks, bun, rust, contract
**Design reference:**
- DN-multi-harness-deploy-model §D29, with its 2026-11-08 amendment and the 2026-12-09 rulings.
- Crucible #1521, #1525, #1528, #1546, #1550, #1622 (0.4.0's release notes), #1839 (0.5.0's).
- PRD-model-b-rationalization D6 (tests test features; the system's own output asserted exactly), D10 (stdlib).
- CR-MDB-082 (`migrate`), CR-MDB-094 (generated files gitignored).

## Context

From Crucible 0.4.0 a client reads a project's test declaration on every run. A bun project declares its
scripts in `package.json`'s `crucible.targets`; a rust project declares its nextest profiles in its
`crucible.toml` as `[targets.<profile>]`. Crucible owns the vocabulary and ships it as a machine-readable schema
beside the clients; Model B's verbs write the declaration through it (DN §D29 amendment).

**The latest statement wins** (user, 2026-11-21; PRD D6): the installed schema and the latest release notes
override #1521–#1550 where they differ.

### Measured at gap analysis (develop `835d37d`, 2026-12-09)

**The schema.** `~/.crucible/crucible-clients.json` lists `declaration_schema` with its `path`
(`crucible-declaration.schema.json` beside the clients) and `version` (13). The file has a top-level `version`,
`stacks` (bun, rust, arduino, maven, python, go, eda), `tables`, `reserved_frameworks`, `skip_rule` and `writer`.

- **`writer`:** a writer writes the stacks and fields it knows and always writes `framework`. It never removes a
  field it does not know. On a newer schema version it still writes what it knows, warns naming the version and is
  not blocked. With no schema it writes nothing it cannot check, warns and is not blocked.
- **bun:** `package.json` `crucible.targets`, one entry per script name.
  - The gate reads only `test:<tier>` keys; the entry marked `"test": true` (at most one, its script present with
    a body) is exempt.
  - `framework` (`bun-test`, `vitest`, `playwright`, `playwright-bdd`) is required, with exactly one of `stream`
    (`{"codec": "crucible-events", "path": "env:CRUCIBLE_STREAM"}`) or `junit` (`"flag"` or `"env:<VAR>"`).
  - `console` is optional, only on a `junit` entry. `coverage` is only `"lcov"`, only on a `bun-test` entry with
    `junit: "flag"`.
  - The package keys `crucible.testScript`, `crucible.reportPath` and `crucible.rawReport` are refused.
  - `[bun] package_dir` in `crucible.toml` names the directory holding `package.json` when it is not the project
    directory.
- **rust:** `crucible.toml` `[targets.<profile>]`, keyed by nextest profile. `framework` defaults to `nextest` and
  `stream` to `{codec = "nextest", path = "stdout"}`. `junit`, `console` and `coverage` are refused. The client runs
  a profile with no entry as if it declared the defaults.
- **One namespace.** `[targets.*]` is shared by every stack in `crucible.toml`. A reader skips an entry naming
  another stack's framework; an entry with no framework is rust's.

**Model B today:**
- `init` writes `crucible.toml` (the `[gate] skip` table only) and overwrites one already there. It writes no
  `package.json`.
- `init` takes every value by flag and never reads stdin; `agents` has no prompts; only `migrate` asks (CR-MDB-082).
- No verb writes a `crucible.*` key or a `[targets.*]` table. The bun stack file and the bun skills already say the
  older keys are refused (CR-MDB-108); nothing there moves.
- `package.json` and `crucible.toml` are the project's committed files; neither is in the managed `.gitignore`
  block (CR-MDB-094).

### The user's rulings (2026-12-09, at gap analysis)

- **R1 — only `migrate` asks.** `init` and `agents` write what they detect, or the defaults, and never prompt.
  `migrate` shows the proposed declaration and asks, unless `--yes` (DN §D29's "interactive when the user is",
  narrowed to the verb with something to confirm).
- **R2 — a fresh bun project gets a minimal `package.json`** from `init`, declaring its `test` script.
- **R3 — the step wires Vitest's reporter** by editing `vitest.config.*` when it has the one shape §S5 recognises;
  otherwise it reports the line to add.
- **R4 — the CR splits.** Python's `[targets]` table (the seed's item 5b) moves to CR-MDB-112, the python
  declaration CR, pending Crucible's answers on what the tier verbs read and what a fresh project declares. This CR
  keeps 13 points: bun and rust.

## Specification

### §S1 — The schema reader

1. **Where.** The step reads `declaration_schema.path` and `.version` from `~/.crucible/crucible-clients.json`
   (`$HOME`-relative, as the preflight reads the manifest), then the file. Model B holds no copy of the vocabulary.
2. **What it uses.** For bun and rust: each stack's `location`, its entry `key` rules, its `fields` (values,
   default, required, `excludes`, `requires`), its `refused` fields, bun's `package.refused` keys and bun's
   `stack_table`; and the schema's `reserved_frameworks`.
3. **No schema** (no `declaration_schema` key, or no file, or a file that does not parse): the step writes
   nothing, the verb's `ok` is unchanged, and one warning names the cause and the remediation: "install Crucible's
   released clients with Crucible's own installer", the text the `crucible` requirement already uses.
4. **A newer schema** than the writer knows (the writer records the version it was built against, 13): the step
   writes the stacks and fields it knows, keeps every field it does not know, and warns naming the schema's
   version. It never blocks the verb.
5. **An older schema**, or one lacking a stack or field the writer needs: the step skips what it cannot check and
   warns naming it.

### §S2 — The writers

1. **One writer per file, shared by the three verbs.** Every write is atomic (`atomic_write`), and only the
   declaration's keys change.
2. **`package.json`.**
   - Read with `json`; written back with the file's own indent, line ending and final newline, keeping key order.
   - A file whose unchanged content does not re-serialise byte for byte has its own formatting: it is never
     rewritten. The step reports the declaration to add as a follow-up.
   - The step writes `crucible.targets` and removes the refused package keys. It never changes `scripts` or any
     other key.
3. **`crucible.toml`.**
   - Read with `tomllib`; written by table-scoped text edits: a `[targets.<key>]` table is appended, or its block
     replaced, and nothing outside it changes — other tables, other stacks' entries and comments are kept.
   - A file that does not parse is never edited; the step warns naming it.
4. **Validation.** Before any write, each entry is checked against the schema: required fields, allowed values,
   `excludes`/`requires`, refused fields. An entry that fails is not written, and a warning names it.
5. **A key held by another stack** (an entry naming another stack's framework) is left as it is, and a warning names
   the key.

### §S3 — What the step declares

1. **bun, detected from `package.json`.** Each script named `test` or `test:<name>` whose body runs a recognised
   framework is declared:

   | The body runs | Entry |
   |---|---|
   | `bun test` | `framework = "bun-test"`, `junit = "flag"` |
   | `vitest` | `framework = "vitest"`, the stream form |
   | `playwright test` | `framework = "playwright"`, the stream form |
   | `bddgen` or `playwright-bdd` | `framework = "playwright-bdd"`, the stream form |

   - The `test` script's entry is marked `"test": true`. A `bun-test` marked entry also gets `coverage = "lcov"`.
   - A script whose body runs nothing recognised is not declared, and a follow-up names it.
2. **bun's older keys.** `crucible.testScript` names the script the client used to run: that script is declared as
   in item 1 and marked. `crucible.reportPath` and `crucible.rawReport` are dropped. All three keys are removed; when
   the named script cannot be declared, a follow-up names the old value.
3. **bun's directory.** A standalone project's `package.json` is at the root. In a monorepo the step acts on each
   `package.json` at the root or in a sub-project directory. When exactly one exists and it is in a sub-project
   directory, `[bun] package_dir` names that directory; with more than one, a warning says the client reads one.
4. **rust.** One `[targets.<profile>]` entry, `framework = "nextest"`, for `default` and each `[profile.<name>]` in
   the project's `.config/nextest.toml` (at the root, or in each sub-project of a monorepo).
   - An existing entry keeps its fields; a missing `framework` is added, and the refused `junit`, `console` and
     `coverage` are removed.
5. **Other stacks** (python, maven, arduino, java) are not declared by this CR; their entries are never touched.

### §S4 — `init` and `agents`

1. **`init`** runs the step after it writes `crucible.toml`, for the project's bun and rust stacks, and never
   prompts (R1).
   - `crucible.toml` is written through §S2.3's writer: a file already there keeps its tables, and `init`'s
     `[gate] skip` table is added when missing. This replaces today's overwrite.
   - **A fresh bun project** (a standalone project with no `package.json`) gets a minimal one (R2): `name` the
     project token, a `test` script `bun test`, and `crucible.targets` declaring it as in §S3.1. In a monorepo,
     `init` creates no `package.json` (it cannot tell which sub-project is bun's) and reports a follow-up.
   - **A fresh rust project** gets `[targets.default]`, plus an entry for each profile §S3.4 finds.
   - `--dry-run` plans the writes and writes nothing.
2. **`agents`** brings an existing declaration up to the current shape: §S3.2's older bun keys, §S3.4's rust
   fields, and §S5's wiring for an existing `vitest` entry. It adds no entry for a script or profile that has none,
   and it never prompts.

### §S5 — Vitest's reporter (R3)

1. When the step writes or keeps a `vitest` entry, it checks the project's `vitest.config.ts`, `.mts`, `.js` or
   `.mjs`, beside `package.json`.
2. **Already wired:** the file names `vitest-crucible.ts`. Nothing changes.
3. **The recognised shape:** exactly one `defineConfig({`, one `test: {` inside it, and no `reporters` key. The step
   inserts, as the first line inside `test: {`, at that block's indentation:

   ```ts
   reporters: process.env.CRUCIBLE_REPORTERS ? ["default", `${process.env.CRUCIBLE_REPORTERS}/vitest-crucible.ts`] : ["default"],
   ```

4. **Any other shape**, or no config file: the file is not edited, and a follow-up gives that line and the file to
   add it to.

### §S6 — `migrate`

1. `migrate` runs the step after its `.gitignore` block and before `MODELB_VERSION`, for the project's bun and rust
   stacks, on the project's existing files.
2. **Interactive** (no `--yes`, no `--dry-run`, a TTY): for each file the step would change, it shows the
   declaration to add, change or remove and asks once. A "no" leaves that file as it is and records a follow-up.
3. **`--yes`:** it writes without asking. **`--dry-run`:** it plans and writes nothing.
4. A `migrate` run creates no `package.json`; a bun project without one gets a follow-up.

### §S7 — The envelope

`init`, `agents` and `migrate` each gain one `declaration` key:

- `schema_version`: the version read, or null with no schema;
- `written`, `unchanged`: the files, as project-relative paths;
- `followups`: one line each, in plain words.

Every warning goes into the verb's `warnings`. All three lists are scalar arrays.

### §S8 — The contract

`contracts/crucible-declaration.md` records the interface, as `crucible-envelope.md` records the envelope:

- where the schema is found;
- the parts of it the writer reads (§S1.2);
- the writer rules it honours (§S1.3–§S1.5);
- the two stacks this writer covers;
- that each Crucible release's "Stack declaration changes" notes say what changed.

It is repo-only, like the other contracts.

### §S9 — Tests

- Hermetic: each test builds its schema and `crucible-clients.json` under a temporary `HOME`. The system's own
  output is asserted exactly: the written `package.json`, `crucible.toml` and `vitest.config.*`, and the envelope's
  `declaration` key.
- One conformance check reads the installed schema and asserts that the parts §S1.2 names exist. It skips, naming
  the manifest, when the manifest or the file is absent.
- No census of the repository is pinned.

### §S10 — The cycles

1. **"The schema reader and the writers (§S1–§S2, §S8)"**, red-green.
2. **"What the step declares, in init and agents (§S3–§S5, §S7)"**, red-green.
3. **"The step in migrate (§S6)"**, red-green.
4. **VERIFY**.

## Acceptance criteria

- **AC1:** With no schema, each verb writes no declaration, keeps its `ok`, and warns with the remediation. With a
  schema newer than 13, it writes what it knows, keeps unknown fields, and warns naming the version.
- **AC2:** `init` for a standalone bun project writes the minimal `package.json` of §S4.1 exactly. For a rust
  project it writes `[targets.default]` with `framework = "nextest"`.
- **AC3:** `init` into a directory with a `crucible.toml` keeps that file's tables and comments, and adds the
  `[gate] skip` table only when missing.
- **AC4:** Each row of §S3.1's table yields its entry. bun's older keys are removed, and their script declared and
  marked. A rust entry loses its refused fields and keeps the rest.
- **AC5:** A `package.json` that does not re-serialise byte for byte is not rewritten, and a follow-up names the
  declaration. A `crucible.toml` that does not parse is not edited.
- **AC6:** §S5's recognised `vitest.config.*` gets the reporters line exactly. A wired file is left alone; any other
  shape gets a follow-up.
- **AC7:** `migrate` asks once per file when interactive, writes under `--yes`, and writes nothing under
  `--dry-run`. `agents` and `init` never read stdin.
- **AC8:** The envelope carries §S7's `declaration` key.
- **AC9:** `contracts/crucible-declaration.md` exists with §S8's content (reviewed, not tested).
- **AC10:** The suite is green.

## Out of scope

- **Python's `[targets]` table:** CR-MDB-112 (R4). **Arduino's** and **Maven's** declarations: CR-MDB-110 and
  CR-MDB-111.
- **Playwright's reporter wiring:** the step declares playwright entries but never edits a Playwright config.
- **The board's codec list:** the stream codec `crucible-events` is the one the schema's bun entry names; the step
  does not query the board (the verbs stay offline).
