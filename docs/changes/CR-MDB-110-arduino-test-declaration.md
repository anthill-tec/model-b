# CR-MDB-110 — The declaration step writes an Arduino project's native test targets

**Status:** PENDING. Filed 2026-11-21 as a seed by the user's ruling (CR-MDB-099's item 5a: each stack's
declaration gets one small CR when its Crucible release notes arrive; they arrived with Crucible 0.4.0, #1622).
Specified 2026-12-09 from the gap analysis and the user's rulings R1–R3 (DN-multi-harness-deploy-model §D29).
Pre-review: due — it touches a contract (`contracts/crucible-declaration.md`) and another project's surface
(Crucible's clients read the written entries), and its gap analysis needed the user's rulings.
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
- **R2 — no shipped harness.** The seed's item 3 becomes agent text: the arduino agent definitions state the
  stream rule. No harness file is rendered.
- **R3 — the firmware's own file.** When the firmware is in a sub-project, the step writes that sub-project's
  `crucible.toml`, its keys relative to the sub-project; a missing file gets a follow-up giving the entry.

## Scope

### §S1 — The firmware directory

1. The firmware directory is the directory the root `.env`'s `ARDUINO_CRUCIBLE_PROJECT_DIR` names, relative to the
   project root, when it is set and non-empty; else the project root. Its `crucible.toml` is the arduino
   declaration's file, and every key and Makefile path below is relative to it.
2. A firmware directory named but missing gives one follow-up naming it, and nothing arduino is declared.

### §S2 — Detection

1. **The test places** are `tests/native`, `tests/sim` and `tests/hil` under the firmware directory. A place whose
   `Makefile` holds a `junit` rule yields the key `<place>/junit`. A rule is a line matching `^<target>\s*:`.
2. **The tier targets:** each `junit-<tier>` rule in `tests/native/Makefile`, for a tier the schema's arduino part
   does not restrict (any `junit-` followed by a name), yields `tests/native/junit-<tier>`.
3. **R1:** a detected key is declared only when its place's `Makefile` contains the text `CRUCIBLE_STREAM`.
   Otherwise the key gets one follow-up: the `[targets."<key>"]` entry to add, and that the Makefile must first
   write one `test-end` line per test to the file `CRUCIBLE_STREAM` names (§S5's rule).
4. A Makefile that cannot be read as UTF-8 gives a warning naming it, and none of its keys are declared.
5. The entry declared is the schema's: `framework` its arduino value, `stream` its codec and path values. The step
   holds no copy: the values come from the installed schema (CR-MDB-099 §S1), and a schema with no arduino part, or
   one whose fields name no single value, gives a warning and declares nothing arduino.

### §S3 — The three verbs

1. **`init`** declares every detected key (§S2) in the firmware's `crucible.toml`. When the firmware directory is
   the root, that is the file `init` writes; when it is a sub-project, its file is edited if it exists, else a
   follow-up gives the entries.
2. **`agents`** brings every existing arduino entry to the current shape — a refused field removed, a wrong or
   missing `framework` or `stream` field set — and adds none. An entry naming another stack's framework is left.
3. **`migrate`** detects as `init` does and upgrades as `agents` does, writing only into an existing file; it asks
   before writing as it does for the other stacks (CR-MDB-099 §S6), and `--yes` takes what is detected.
4. Every read, check and question comes before the first write; `--dry-run` writes nothing and lists the planned
   file in `written`; a refusal or a "no" leaves the file as it was.
5. The envelope's `declaration` key is present when the stacks include arduino, as for bun and rust; its
   `written` and `unchanged` name the firmware's file by its project-relative path.

### §S4 — The contract

`contracts/crucible-declaration.md` gains the arduino paragraph (where the entry lives, its key, its fields, the
refused fields, R1's condition), and its "not written by this writer" line drops arduino.

### §S5 — The stream rule in the agent text (R2)

`generator/stacks/arduino.toml`'s make-contract line gains the stream rule: when `CRUCIBLE_STREAM` is set, the
Makefile's test binaries write one `test-end` line per test to that file, written and flushed as the test ends, with
no `run-start` or `run-end` line; when it is unset they write nothing; and a target is declared in `crucible.toml`
only once its Makefile does this. The four arduino agent definitions are regenerated.

## Acceptance criteria

- **AC1 (§S1):** with `ARDUINO_CRUCIBLE_PROJECT_DIR=fw` in the root `.env`, `init`, `agents` and `migrate` read
  `fw/tests/*/Makefile` and write `fw/crucible.toml`, keys relative to `fw`; unset, they use the root. A named
  directory that is missing gives exactly one follow-up and declares nothing arduino.
- **AC2 (§S2.1–§S2.2):** a firmware with `tests/native/Makefile` (rules `junit` and `junit-module`) and
  `tests/hil/Makefile` (rule `junit`), each mentioning `CRUCIBLE_STREAM`, gets exactly the keys
  `tests/native/junit`, `tests/native/junit-module` and `tests/hil/junit`, each entry exactly
  `framework = "arduino-native"` and `stream = { codec = "crucible-events", path = "env:CRUCIBLE_STREAM" }`.
  A place with no Makefile, or a Makefile with no `junit` rule, yields no key.
- **AC3 (§S2.3, R1):** a Makefile not mentioning `CRUCIBLE_STREAM` yields no entry and one follow-up per detected
  key, naming the key and the stream rule; `crucible.toml` is left unchanged.
- **AC4 (§S2.4–§S2.5):** an unreadable Makefile gives one warning naming it; a schema with no arduino part gives a
  warning and declares nothing arduino; in both, the verb's `ok` is kept.
- **AC5 (§S3.2):** `agents` over an entry with `junit = "flag"`, `framework = "x"` and no `stream` rewrites it to
  exactly the schema's entry; an entry already right is left byte for byte; an entry with another stack's framework
  is left; no entry is added for a detected key with none.
- **AC6 (§S3.1, §S3.3, R3):** with the firmware in a sub-project whose `crucible.toml` is missing, `init` and
  `migrate` create no file there and give a follow-up holding the entries as TOML; `migrate` without `--yes` asks
  before editing an existing file, and a "no" leaves it unchanged and lists it in `unchanged`.
- **AC7 (§S3.4):** `--dry-run` writes nothing and lists the planned file in `written`; a refusal (a
  `crucible.toml` that does not parse) writes nothing.
- **AC8 (§S3.5):** the envelope of each verb carries `declaration` when the stacks include arduino, its `written` or
  `unchanged` naming the firmware's file by its project-relative path; it carries none when no stack is bun, rust or
  arduino.
- **AC9 (§S4, reviewed):** the contract's arduino paragraph matches the installed schema's arduino part and R1.
- **AC10 (§S5):** the rendered arduino agent definitions state the stream rule; `generator/build.py --check` is
  clean.
- **AC11 (conformance):** an entry written by the step is accepted by the installed arduino client's own entry check
  (no fault), shown by VERIFY against a sandbox project.

## Non-goals

- A stream writer for Unity, or any arduino harness file (R2).
- Declaring a target whose Makefile writes no stream (R1).
- Maven and python declarations (CR-MDB-111, CR-MDB-112).
