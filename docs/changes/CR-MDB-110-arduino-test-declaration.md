# CR-MDB-110 — The declaration step writes an Arduino project's native test targets

**Status:** COMPLETED (plan 284, cycles 405–408; VERIFY 407 approved with S1–S2 and N1–N4, all fixed by the user's
ruling in FIX cycle 408; editable-install run and pre-merge gate 5514 tests, 14,498 results, 0 failed, 1 pending; empty
`HOME` 5509 tests, 15 skips, the home left empty; clean runner 5445 tests, 0 failed, 30 skips; coverage 8756/9432,
92.8%, no drop; merge approved by the user 2026-12-10). Filed 2026-11-21 as a seed by the user's ruling (CR-MDB-099's item 5a: each stack's
declaration gets one small CR when its Crucible release notes arrive; they arrived with Crucible 0.4.0, #1622).
Specified 2026-12-09 from the gap analysis and the user's rulings R1–R3 (DN-multi-harness-deploy-model §D29).
Pre-review: ran — it touches a contract (`contracts/crucible-declaration.md`) and another project's surface
(Crucible's clients read the written entries), and its gap analysis needed the user's rulings; verdict FOLD-FIRST, its
findings P1–P9 folded into §S1–§S5 and the acceptance criteria, P4 by the user's ruling R4.
**Type:** feature (`init`, `agents`, `migrate`; stack data)
**Priority:** P2 — release 1.0.0, wave 2 (board-authoritative: read `queue`).
**Points:** 5 (re-scored at gap analysis from 3: detection over the test places and tier targets, the
firmware's own `crucible.toml`, the agent text).
**Depends on:** CR-MDB-099 (merged: the declaration step, the schema reader and `contracts/crucible-declaration.md`).
**Labels:** scaffold, migrate, crucible, stacks, arduino
**Design reference:** DN-multi-harness-deploy-model §D29 (rulings of 2026-12-09, CR-MDB-110); CR-MDB-099; CR-MDB-084
(the arduino layout and make contract); the installed declaration schema v13, its `stacks.arduino` part; the
installed arduino client's declared-stream reading; Crucible 0.4.0 release notes (#1622).

## Context

From Crucible 0.4.0 the arduino client reads a `[targets."<dir>/<target>"]` entry from the firmware's own
`crucible.toml` — the file in the client's project directory (`--project-dir`, else `ARDUINO_CRUCIBLE_PROJECT_DIR`,
else the working directory). The key is the native directory, relative to that project directory, joined by `/`
to the make target. A declared entry is `framework = "arduino-native"` with `stream = { codec = "crucible-events",
path = "env:CRUCIBLE_STREAM" }`; every field is required, and `junit`, `console` and `coverage` are refused. An entry
at fault refuses the run before `make`.

A declared target runs with `CRUCIBLE_STREAM` set to a file, into which the Makefile is expected to write one
`test-end` line per test. A declared target whose Makefile writes nothing still runs, but every run warns
(`declared-stream-not-held`), files from its JUnit XML instead, and loses its live per-test progress. No arduino
project's Makefile writes the stream today, and Model B ships no arduino harness: each project's Makefile and
Unity runner are its own.

CR-MDB-099's declaration step (`init`, `agents`, `migrate`) writes bun and rust. This CR adds arduino to it.

## Rulings (user, 2026-12-09)

- **R1 — declared only when the Makefile writes the stream.** A target is declared only when its Makefile
  mentions `CRUCIBLE_STREAM`; otherwise the step gives a follow-up naming the entry and what the Makefile must do
  first.
- **R2 — no shipped harness.** The seed's item 3 becomes stack text: the arduino agent definitions and the
  `arduino-stack` skill state the stream rule. No harness file is rendered.
- **R3 — the firmware's own file.** When the firmware is in a sub-project, the step writes that sub-project's
  `crucible.toml`, its keys relative to the sub-project; a missing file gets a follow-up giving the entry.
- **R4 — an existing entry is upgraded whatever its Makefile** (pre-review P4). An existing arduino entry in an old
  shape — one the client refuses today — is brought to the stream shape even when its Makefile does not mention
  `CRUCIBLE_STREAM`, and that key gets R1's follow-up. R1 governs only the keys the step adds.

## Scope

### §S1 — The firmware directory

1. The firmware directory is the directory the root `.env`'s `ARDUINO_CRUCIBLE_PROJECT_DIR` names, relative to the
   project root, when it is set and non-empty; else the project root. The value is normalised: `.`, `./` and an
   empty path after normalising are the root, and a trailing `/` is dropped. Its `crucible.toml` is the arduino
   declaration's file, and every key and Makefile path below is relative to it. `init` reads the target's root
   `.env` as it is before `init` writes it; a fresh target has none, so its firmware directory is the root.
2. A value that names no usable firmware directory gives one follow-up naming the value and why, and nothing
   arduino is declared: the directory is missing; the path names a file; the value is absolute or resolves outside
   the project root; or, when it is not the root, the directory holds no `.env` (the client refuses such a
   directory, CR-MDB-084).

### §S2 — Detection

1. **The test places** are `tests/native`, `tests/sim` and `tests/hil` under the firmware directory. A place whose
   `Makefile` holds a `junit` rule yields the key `<place>/junit`. A rule is a line matching `^<target>\s*:`, the
   client's own reading.
2. **The tier targets:** each `junit-<tier>` rule in `tests/native/Makefile`, for `<tier>` one of `unit`, `module`,
   `integration`, `e2e` and `bdd` (the tiers whose verbs run a declared `junit-<tier>`), yields
   `tests/native/junit-<tier>`. Any other `junit-` rule yields no key.
3. **R1:** a detected key with no entry is added only when its place's `Makefile` contains the text
   `CRUCIBLE_STREAM`. Otherwise the key gets one follow-up: the `[targets."<key>"]` entry to add, that the Makefile
   must first write one `test-end` line per test to the file `CRUCIBLE_STREAM` names (§S5's rule), and then to run
   `modelb-axi migrate`. The check is by text and per Makefile: `include`d files are not followed, and every key of
   one Makefile shares its verdict. This approximation is accepted.
4. A Makefile that cannot be read (an I/O error, or text that is not UTF-8) gives a warning naming it, and none of
   its keys are added.
5. The entry declared is the schema's: `framework` its arduino value, `stream` its codec and path values. The step
   holds no copy: the values come from the installed schema (CR-MDB-099 §S1). A schema with no arduino part, or
   whose `framework`, `stream.codec` or `stream.path` does not name exactly one value, gives a warning and declares
   nothing arduino.
6. **Each stack checks its own entries.** `write_crucible_toml` checks and upgrades each `[targets.*]` entry
   against the stack whose step declared it, and the contract's rule that an entry naming another stack's framework
   is left applies per stack; a rust entry is still checked as rust's. With the firmware at the root and the stacks
   including both rust and arduino, one file holds both stacks' entries: a key of the form `<place>/<target>` for a
   §S2 place is arduino's, and rust's step skips it; any other key stays rust's as before.

### §S3 — The three verbs

1. **`init`** adds every detected key (§S2) to the firmware's `crucible.toml`. When the firmware directory is the
   root, that is the file `init` writes; when it is a sub-project, its file is edited if it exists, else a follow-up
   gives the entries as TOML and ends "then run `modelb-axi migrate`".
2. **`agents`** brings every existing arduino entry (§S2.6) to the current shape — a refused field removed, a wrong
   or missing `framework` or `stream` field set — whatever its Makefile (R4), giving R1's follow-up for a key whose
   Makefile does not mention `CRUCIBLE_STREAM`; it adds no entry. An entry naming another stack's framework is left,
   and an entry already right is left byte for byte.
3. **`migrate`** detects as `init` does and upgrades as `agents` does, writing only into an existing file; it asks
   before writing as it does for the other stacks (CR-MDB-099 §S6), and `--yes` takes what is detected, unasked.
4. Every read, check and question comes before the first write; `--dry-run` writes nothing and lists the planned
   file in `written`; a refusal or a "no" leaves the file as it was. A firmware `crucible.toml` that cannot be read
   gives a warning and is left. An existing entry the writer cannot edit in place (a `stream` sub-table, or dotted
   keys) leaves the whole file unwritten with a follow-up, as the contract's writer rules say.
5. The envelope's `declaration` key is present when the stacks include arduino, as for bun and rust; its `written`
   and `unchanged` name the firmware's file by its project-relative path, except a missing file (§S3.1), which is in
   neither and has its follow-up.

### §S4 — The contract

`contracts/crucible-declaration.md` gains the arduino paragraph (where the entry lives, its key, its fields, the
refused fields, R1's condition and R4), its "not written by this writer" line drops arduino, and its rule that an
entry with no framework is rust's gains §S2.6's exception for an arduino key.

### §S5 — The stream rule in the stack text (R2)

`generator/stacks/arduino.toml`'s make-contract line, and `generator/skills/arduino-stack/references/orchestration.md`,
state the stream rule: when `CRUCIBLE_STREAM` is set, the Makefile's test binaries write one `test-end` line per test
to that file, written and flushed as the test ends, with no `run-start` or `run-end` line; when it is unset they write
nothing; and a target is declared in `crucible.toml` only once its Makefile does this. The four arduino agent
definitions are regenerated.

## Acceptance criteria

- **AC1 (§S1):** with `ARDUINO_CRUCIBLE_PROJECT_DIR=fw` in the root `.env` and `fw/.env` present, `init`, `agents`
  and `migrate` read `fw/tests/*/Makefile` and write `fw/crucible.toml`, keys relative to `fw`; unset, `.` or `./`,
  they use the root; `fw/` is `fw`. Each of a missing `fw`, a file `fw`, `../fw`, an absolute path and an `fw`
  without `.env` gives exactly one follow-up naming the value and declares nothing arduino. `init` on a target with
  no `.env` uses the root.
- **AC2 (§S2.1–§S2.2):** a firmware with `tests/native/Makefile` (rules `junit`, `junit-module`, `junit-regression`
  and `junit-foo`) and `tests/hil/Makefile` (rule `junit`), each mentioning `CRUCIBLE_STREAM`, gets exactly the keys
  `tests/native/junit`, `tests/native/junit-module` and `tests/hil/junit`, each entry exactly
  `framework = "arduino-native"` and `stream = { codec = "crucible-events", path = "env:CRUCIBLE_STREAM" }`.
  A place with no Makefile, or a Makefile with no `junit` rule, yields no key.
- **AC3 (§S2.3, R1):** a Makefile not mentioning `CRUCIBLE_STREAM` yields no new entry and one follow-up per detected
  key, naming the key, the stream rule and `modelb-axi migrate`; `crucible.toml` is left unchanged.
- **AC4 (§S2.4–§S2.5):** a Makefile that cannot be read gives one warning naming it; a schema with no arduino part,
  and one whose `stream.codec` lists two values, each give a warning and declare nothing arduino; a schema whose
  `stream.codec` is a different single value has that value written; in each, the verb's `ok` is kept.
- **AC5 (§S2.6, §S3.2, R4):** `agents` over an entry with `junit = "flag"`, `framework = "x"` and no `stream`
  rewrites it to exactly the schema's entry, also when its Makefile lacks `CRUCIBLE_STREAM` (then with R1's
  follow-up); an entry already right is left byte for byte; an entry with another stack's framework is left; no entry
  is added for a detected key with none; an entry with a `stream` sub-table leaves the file unwritten with a
  follow-up. With the firmware at the root and stacks `rust,arduino`, a `tests/native/junit` entry with no
  framework becomes the arduino entry, a profile-keyed entry with none becomes rust's, and an existing rust entry is
  unchanged.
- **AC6 (§S3.1, §S3.3, R3):** with the firmware in a sub-project whose `crucible.toml` is missing, `init` and
  `migrate` create no file there and give a follow-up holding the entries as TOML and naming `modelb-axi migrate`;
  `migrate` without `--yes` asks before editing an existing file, and a "no" leaves it unchanged and lists it in
  `unchanged`; `migrate --yes` writes it unasked.
- **AC7 (§S3.4):** `--dry-run` writes nothing and lists the planned file in `written`; a refusal (a `crucible.toml`
  that does not parse) writes nothing; a firmware `crucible.toml` that cannot be read gives a warning and is left.
- **AC8 (§S3.5):** the envelope of each verb carries `declaration` when the stacks include arduino, its `written` or
  `unchanged` naming the firmware's file by its project-relative path, except when that file is missing (AC6); it
  carries none when no stack is bun, rust or arduino.
- **AC9 (§S4, reviewed):** the contract's arduino paragraph matches the installed schema's arduino part, R1, R4 and
  §S2.6.
- **AC10 (§S5):** the rendered arduino agent definitions and the rendered `arduino-stack` skill state the stream
  rule; `generator/build.py --check` is clean.
- **AC11 (conformance):** a test loads the installed arduino client through `~/.crucible/crucible-clients.json` and
  runs its own entry check on each entry the step writes, finding no fault; it skips, naming the manifest, when the
  manifest, its entry or the file is absent.

## Non-goals

- A stream writer for Unity, or any arduino harness file (R2).
- Adding a target whose Makefile writes no stream (R1); an existing entry is still upgraded (R4).
- Following a Makefile's `include`s for R1's check (§S2.3).
- Maven and python declarations (CR-MDB-111, CR-MDB-112).
