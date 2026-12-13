# CR-MDB-099 — Every project verb declares the project's test tools to Crucible, per modality

**Status:** COMPLETED (plan 283, cycles 400–404; VERIFY 403 approved with S1–S2 and N1–N3, all fixed by the user's
ruling in FIX cycle 404, with one hermeticity line the pre-merge gate found; editable-install run and pre-merge gate
5441 tests, 14,398 results, 0 failed, 1 pending; empty `HOME` 5438 tests, 14 skips, the home left empty; clean runner
5374 tests, 0 failed, 29 skips; coverage 8590/9271, 92.7%, a drop from 92.9% the user approved; merge approved by the
user 2026-12-09). This CR was filed as a seed on 2026-11-04 by the user's rulings (DN §D29; the user's suggestion
relayed by Crucible #1528), widened on 2026-11-08 (Crucible #1546, DN §D29 amendment) and on 2026-12-07 (python's
`[targets]` table, from CR-MDB-117's gap analysis). It was specified on 2026-12-09 from the gap analysis and the
user's rulings R1–R5 below; R4 moves python's table to CR-MDB-112. Pre-review: ran 2026-12-09 at develop
`98b6fe7` (the CR adds a contract, is 8 points or more, and its gap analysis needed rulings), verdict FOLD-FIRST; its
findings P1–P16 are folded into §S1–§S9 and the acceptance criteria.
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
- **R5 — the minimal `package.json` carries `"version": "0.1.0"`** (at the pre-review fold, P14): a first
  release is a minor version under semantic versioning, and a project
  releasing to npm has the version source its release workflow reads.

## Specification

### §S1 — The schema reader

1. **Where.** The step reads `declaration_schema.path` and `.version` from Crucible's manifest,
   `~/.crucible/crucible-clients.json`, through the same home seam the preflight uses
   (`capabilities.crucible_manifest_path`), then reads the file. Model B holds no copy of the schema's vocabulary.
2. **What it uses.** For bun and rust:
   - each stack's `location`;
   - its entry's `key` rules — bun's `gate` (`test:<tier>`, the marked entry exempt) and `marker` (field `test`,
     values `[true]`, `at_most` 1, its script present with a body);
   - the entry's `requires.one_of`, `open`, `other_stacks` and `shape`;
   - its `fields` (values, default, required, `excludes`, `requires`, `when`) and `refused` fields;
   - bun's `package.refused` keys and bun's `stack_table` with its `shape`;
   - the schema's `reserved_frameworks`.
3. **Value shapes.** A field's `values` are checked by their shape:
   - a list: the value is one of it;
   - `pattern`: the value matches the pattern's form (`flag`, or `env:` followed by a variable name);
   - `path`: the path exists and holds what the schema names (`package.json` for `[bun] package_dir`);
   - `board-listed`: the value is a non-empty string (the step is offline, so the board's list is not read).
   - Any other shape is one the writer does not know (§S1.6).
4. **The one constant Model B holds** (P1). The schema's bun `stream.codec` is board-listed and names no value. The
   stream form the step writes, `{"codec": "crucible-events", "path": "env:CRUCIBLE_STREAM"}`, takes its codec from a
   Model B constant. §S8's contract records it, and Model B asks Crucible to name it in the schema.
5. **No schema** (no `declaration_schema` key, no file, or a file that does not parse): the step writes nothing, the
   verb's `ok` is unchanged, and one warning names the cause and the remediation "install Crucible's released clients
   with Crucible's own installer", the text the `crucible` requirement already uses.
6. **A newer schema** than the writer knows (the writer records the version it was built against, 13): the step
   writes the stacks and fields it knows, keeps every field it does not know, and warns naming the schema's version.
   It never blocks the verb.
7. **An older schema**, or one lacking a stack, field or value shape the writer needs: the step skips what it cannot
   check and warns naming it.
8. **Only for bun and rust** (P13). The step, its schema read and its warnings run only when the project's stacks
   include bun or rust. Otherwise the verb's envelope has no `declaration` key.

### §S2 — The writers

1. **One writer per file, shared by the three verbs.** Every write is atomic (`atomic_write`), and only the keys this
   section names change.
2. **`package.json`** (P7).
   - It is read with `json`. A file that is not valid JSON, starts with a byte order mark, has a top-level value that
     is not an object, or has `crucible` or `crucible.targets` that is not an object is not written; a follow-up names
     it.
   - It is written back with `json.dumps(…, ensure_ascii=False)` and the default separators, at the file's detected
     indent (spaces or a tab), with its line ending and its final newline, keeping key order.
   - A file whose unchanged content does not re-serialise byte for byte under those parameters has its own formatting.
     It is never rewritten; a follow-up gives the declaration to add.
   - A new `crucible` key is appended last at the top level, and a new `targets` key last inside `crucible`.
   - The step writes `crucible.targets` and removes the refused package keys. It never changes `scripts` or any other
     key.
3. **`crucible.toml`** (P8).
   - It is read with `tomllib`. A file that does not parse is not edited; a warning names it.
   - Writes are table-scoped text edits: a `[targets.<key>]`, `[gate]` or `[bun]` table is appended, or a key is added
     or replaced inside it. Nothing outside the table changes: other tables, other stacks' entries and comments are
     kept.
   - After each edit the new text is parsed again with `tomllib`. When the result is not the intended data — for
     example an entry written with dotted keys, an inline table, or a sub-table apart from its parent — nothing is
     written, and a follow-up gives the entry to add.
   - An existing `[gate]` keeps its keys; `skip` is added only when absent. An existing `[bun] package_dir` that
     differs from the one the step finds is kept, with a warning.
4. **Validation.** Before any write, each entry is checked against the schema (§S1.2–§S1.3). An entry the step
   creates and that fails is not written; a warning names it. An existing entry is §S3's to handle.
5. **A key held by another stack** (an entry naming another stack's framework) is left as it is, and a warning names
   the key.

### §S3 — What the step declares

1. **bun's scripts** (P4). The step reads each script named `test` or `test:<name>` in `package.json`.
   - **Parsing.** The body is split into commands on `&&`, `||`, `;` and `|`, and each command is split with
     `shlex`. Leading environment assignments are dropped, then one runner prefix: `bunx`, `npx`, `bun x`,
     `bun run`, `pnpm exec` or `yarn`.
   - **Recognised commands**, matched on the executable and its subcommand:

     | The command | Entry |
     |---|---|
     | `bun test` | `framework = "bun-test"`, `junit = "flag"` |
     | `vitest`, or `vitest run` | `framework = "vitest"`, the stream form |
     | `playwright test` | `framework = "playwright"`, the stream form |
     | `bddgen`, or `playwright-bdd` | `framework = "playwright-bdd"`, the stream form |

   - **Precedence.** A body with a `bddgen` or `playwright-bdd` command and a `playwright test` command is
     `playwright-bdd`. Any other body with two different recognised commands is not declared.
   - **bun-test only last.** A `bun test` script is declared only when `bun test` is the body's last command,
     because the client appends its report flags to the end of the script. Otherwise a follow-up names the script.
   - **No watch mode.** A command with `--watch`, `vitest watch` or `vitest dev`, or `--ui`, is not declared.
   - **Not recognised.** A script whose body has no recognised command is not declared, and a follow-up names it.
2. **The marked entry** (P3). At most one entry carries `"test": true`.
   - An existing marked entry is kept, and nothing else is marked.
   - Otherwise the script named by an older `crucible.testScript` is marked; failing that, the `test` script.
   - A `bun-test` entry the step marks also gets `coverage = "lcov"`.
3. **An existing bun entry** (P3) keeps its fields. The step adds only a missing `framework`, and a missing record
   (`junit` or `stream`), as item 1 would declare them.
4. **bun's older keys.** `crucible.testScript`, `crucible.reportPath` and `crucible.rawReport` are removed. The script
   `testScript` named is declared as in item 1 and marked as in item 2. When that script cannot be declared, a
   follow-up names the old value.
5. **bun's directory.** A standalone project's `package.json` is at its root. In a monorepo, the step acts on each
   `package.json` at the root or in a sub-project directory.
   - When exactly one exists and it is in a sub-project directory, `[bun] package_dir` names that directory.
   - With more than one, a warning says the client reads one.
6. **Playwright's reporter** (P6). Every `playwright` or `playwright-bdd` entry the step writes or keeps gets a
   follow-up. It names the reporter, `$CRUCIBLE_REPORTERS/playwright-crucible.ts`, and the Playwright config file to
   add it to. The step never edits a Playwright config.
7. **rust.** One `[targets.<profile>]` entry, `framework = "nextest"`, is declared for `default` and for each
   `[profile.<name>]` in the project's `.config/nextest.toml` (at the root, or in each sub-project of a monorepo).
   - **An existing entry** (P16) keeps its fields. A missing `framework` is added, and the refused `junit`, `console`
     and `coverage` are removed. Any other fault (for example a `stream.path` that is not `stdout`) is kept, with a
     warning naming the field.
   - **Several sub-projects** (P9) share the root file's one `[targets.*]` namespace. An entry is written once. When
     an existing entry under the same key differs, it is kept, with a warning naming the key and the sub-projects.
8. **Other stacks** (python, maven, arduino, java) are not declared by this CR, and their entries are never touched.

### §S4 — `init` and `agents`

1. **`init`** runs the step for the project's bun and rust stacks and never prompts (R1).
   - `crucible.toml` is written through §S2.3's writer. A file already there keeps its tables, and `init`'s `[gate]`
     `skip` is added when missing. This replaces today's overwrite.
   - **A fresh bun project** (a standalone project with no `package.json`) gets a minimal one (R2, R5): these bytes,
     with `<token>` the project token:

     ```json
     {
       "name": "<token>",
       "version": "0.1.0",
       "scripts": {
         "test": "bun test"
       },
       "crucible": {
         "targets": {
           "test": {
             "framework": "bun-test",
             "junit": "flag",
             "coverage": "lcov",
             "test": true
           }
         }
       }
     }
     ```

     followed by one newline. In a monorepo `init` creates no `package.json`, since it cannot tell which sub-project
     is bun's, and reports a follow-up.
   - **A fresh rust project** gets `[targets.default]`, with `framework = "nextest"`, plus an entry for each profile
     §S3.7 finds.
2. **`agents`** brings an existing declaration up to the current shape: §S3.3–§S3.4's bun entries and older keys,
   §S3.7's rust fields, and §S5's wiring for an existing `vitest` entry. It adds no entry for a script or profile that
   has none, and it never prompts.
3. **Ownership** (P11). The step's edits are declaration-scoped edits to the project's own files (`package.json`,
   `crucible.toml`, `vitest.config.*`). They are the one exception to the rule "files without a marker are never
   written", and `--force-managed` has no effect on them. The `agents` help text says so.
4. **Order** (P10). The schema read, detection, validation and rendering happen in each verb's pre-write phase,
   before its first write. `--dry-run` plans the writes and writes nothing.

### §S5 — Vitest's reporter (R3, P5)

1. When the step writes or keeps a `vitest` entry, it looks for the config file the script names with `--config` or
   `-c`. Otherwise it looks for `vitest.config.ts`, `.mts`, `.js` or `.mjs` beside `package.json`.
2. **No such file** (vitest would then read `vite.config.*`), or a script that passes `--root`: the step edits
   nothing, and a follow-up gives the line and names the file.
3. **Already wired:** the file names `vitest-crucible.ts`. Nothing changes.
4. **The recognised shape:**
   - exactly one line containing `defineConfig({`;
   - exactly one line that ends with `test: {` after it;
   - the next non-blank line is not the block's closing `}`, so the block is not empty;
   - no line inside the block starts with `reporters:` after its indentation.

   The step inserts this line as the first line inside `test: {`, at the indentation of the next non-blank line:

   ```ts
   reporters: process.env.CRUCIBLE_REPORTERS ? ["default", `${process.env.CRUCIBLE_REPORTERS}/vitest-crucible.ts`] : ["default"],
   ```

5. **Any other shape:** the file is not edited, and a follow-up gives that line and the file to add it to.

### §S6 — `migrate`

1. **Before the first write** (P10), `migrate` reads the schema, detects, validates, renders the declaration and asks
   its questions. The step's writes run after the `.gitignore` block and before the trust step.
2. **Interactive** (no `--yes`, no `--dry-run`, a TTY): for each file the step would change, `migrate` shows the
   declaration it adds, changes or removes, and asks once. A "no" leaves that file as it is and records a follow-up.
3. **`--yes`:** it writes without asking. **`--dry-run`:** it plans and writes nothing.
4. **No new files** (P15). A `migrate` run creates no `package.json` and no `crucible.toml`. A bun project without
   `package.json`, or a rust project without `crucible.toml`, gets a follow-up.
5. **An I/O error** during the step's writes exits as `migrate`'s other write errors do (3), and the envelope's
   `declaration` lists the files already written. `init` and `agents` handle an I/O error the same way their other
   writes do.

### §S7 — The envelope

`init`, `agents` and `migrate` each gain one `declaration` key when the stacks include bun or rust (§S1.8):

- `schema_version`: the version read, or null with no schema;
- `written`: the files written, or under `--dry-run` the files that would be, as project-relative paths;
- `unchanged`: the files the step read and left as they were;
- `followups`: one line each, in plain words.

Every warning goes into the verb's `warnings`. All three lists are scalar arrays.

### §S8 — The contract

`contracts/crucible-declaration.md` records the interface, as `crucible-envelope.md` records the envelope:

- where the schema is found;
- the parts of it the writer reads (§S1.2), and the value shapes it checks (§S1.3);
- the one constant Model B holds, the bun stream form (§S1.4);
- the writer rules it honours (§S1.5–§S1.7);
- the two stacks this writer covers;
- that each Crucible release's "Stack declaration changes" notes say what changed.

It is repo-only, like the other contracts.

### §S9 — Tests

- **Hermetic** (P12). Each new test builds its schema and manifest under a temporary home. Every existing test module
  that runs `init`, `agents` or `migrate` with a bun or rust stack pins the manifest's home to a temporary directory,
  so no test reads the installed schema.
- **The system's own output is asserted exactly:** the written `package.json`, `crucible.toml` and `vitest.config.*`,
  and the envelope's `declaration` key.
- **One conformance check** reads the installed schema and asserts that the parts §S1.2 names exist. It skips, naming
  the manifest, when the manifest or the file is absent.
- No census of the repository is pinned.

### §S10 — The cycles

1. **"The schema reader and the writers (§S1–§S2, §S8)"**, red-green.
2. **"What the step declares, in init and agents (§S3–§S5, §S7)"**, red-green.
3. **"The step in migrate (§S6)"**, red-green.
4. **VERIFY**.

## Acceptance criteria

- **AC1:** With no schema, each verb writes no declaration, keeps its `ok`, and warns with the remediation. With a
  schema newer than 13, it writes what it knows, keeps unknown fields, and warns naming the version. A project with
  neither bun nor rust reads no schema and has no `declaration` key.
- **AC2:** `init` for a standalone bun project writes §S4.1's `package.json` byte for byte. For a rust project it
  writes `[targets.default]` with `framework = "nextest"`.
- **AC3:** `init` into a directory with a `crucible.toml` keeps that file's tables and comments, and adds `[gate]`'s
  `skip` only when missing.
- **AC4:**
  - Each row of §S3.1's table yields its entry.
  - The precedence, bun-test-last, watch and not-recognised rules hold.
  - At most one entry is marked, by §S3.2's order.
  - bun's older keys are removed, and their script declared.
  - A rust entry loses its refused fields, keeps the rest, and has any other fault warned.
- **AC5:**
  - Each malformed `package.json` of §S2.2, and one that does not re-serialise byte for byte, is not rewritten, with a
    follow-up.
  - A non-ASCII `package.json` in the standard form is rewritten.
  - A `crucible.toml` that does not parse, or whose edit would not parse to the intended data, is not edited.
- **AC6:** §S5's recognised `vitest.config.*` gets the reporters line exactly. A wired file is left alone, and any
  other shape gets a follow-up. Every playwright entry gets §S3.6's follow-up.
- **AC7:**
  - `migrate` asks once per file when interactive, writes under `--yes`, and writes nothing under `--dry-run`.
  - `migrate` creates no `package.json` or `crucible.toml`.
  - `agents` and `init` never read stdin.
- **AC8:** The envelope carries §S7's `declaration` key.
- **AC9:** `contracts/crucible-declaration.md` exists with §S8's content (reviewed, not tested).
- **AC10:** The suite is green, and no test reads the installed schema except §S9's conformance check.

## Out of scope

- **Python's `[targets]` table:** CR-MDB-112 (R4). **Arduino's** and **Maven's** declarations: CR-MDB-110 and
  CR-MDB-111.
- **Editing a Playwright config:** §S3.6 gives a follow-up instead.
- **The board's codec list:** the verbs stay offline, so a board-listed value is checked only as a non-empty string
  (§S1.3), and the bun stream codec is §S1.4's constant.
