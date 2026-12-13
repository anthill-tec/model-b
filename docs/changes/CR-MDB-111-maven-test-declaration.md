# CR-MDB-111 — The declaration step writes a Maven project's test tiers

**Status:** COMPLETED (plan 285, cycles 409–412; VERIFY 411 approved with S1–S2 and N1–N5, all fixed by the user's
ruling in FIX cycle 412; editable-install run and pre-merge gate 5579 tests, 14,592 results, 0 failed, 1 pending; empty
`HOME` 5572 tests, 16 skips, the home left empty; clean runner 5508 tests, 0 failed, 31 skips; coverage 8877/9556,
92.9%, no drop; merge approved by the user 2026-12-10). Filed 2026-11-21 as a seed, by the user's ruling: it keeps CR-MDB-099's item 5a, under
which each stack's declaration gets one small CR when its Crucible release notes arrive. Those notes arrived with
Crucible 0.4.0, #1622. Specified 2026-12-10 from the gap analysis and the user's rulings R1–R2, recorded in
DN-multi-harness-deploy-model §D29.
Pre-review: ran (CR-MDB-111-SPEC-REVIEW, FOLD-FIRST, P1–P8 folded 2026-12-10). It touches a contract (`contracts/crucible-declaration.md`) and another project's surface (Crucible's
maven client reads the written entries), and its gap analysis needed the user's rulings.
**Type:** feature (`init`, `agents`, `migrate`; stack data)
**Priority:** P2 — release 1.0.0, wave 2 (board-authoritative: read `queue`).
**Points:** 5, re-scored at gap analysis from 3. The added work is tier detection from the pom, the ownership of
tier keys and the three verbs' wiring.
**Depends on:** CR-MDB-099 (merged: the declaration step, the schema reader and `contracts/crucible-declaration.md`);
CR-MDB-110 (merged: the per-stack writer).
**Labels:** scaffold, migrate, crucible, stacks, quarkus
**Design reference:**
- DN-multi-harness-deploy-model §D29 (rulings of 2026-12-10, CR-MDB-111);
- CR-MDB-099; CR-MDB-110;
- the installed declaration schema v13, its `stacks.maven` part and `skip_rule`;
- the installed maven client's console declaration and its runnable tiers;
- Crucible 0.4.0 release notes (#1622, CR-CRU-237).

## Context

From Crucible 0.4.0 the maven client reads a `[targets.<tier>]` entry from the project's own `crucible.toml`, the one
beside `.env` in the client's project directory. The key is the tier itself (`unit`, `module`, `integration`, `e2e`,
`bdd`, `regression`; `test` reads `unit`). The entry is:

```toml
[targets.regression]
framework = "surefire"
console = "surefire-console"
```

Both fields are required, and `junit`, `stream` and `coverage` are refused. A declared tier changes only the console:
- **Before a run:** a run with an agent reads the board's health, and is refused unless the board lists
  `surefire-console` under `codecs.view`.
- **During a run:** the client relays the Maven console to the board.
- **An undeclared tier:** it runs as before.

**Which tiers can run:**
- unit, integration and regression run under Maven's lifecycle with no profile;
- module runs with `--module`, or under a declared `module` profile;
- e2e and bdd run only under a profile whose id is the tier.

The client reads profile ids from the Maven directory's `pom.xml`. That directory is `--maven-dir`, else
`$MVN_CRUCIBLE_MAVEN_DIR`, else the root `.env`'s `CRUCIBLE_MAVEN_DIR`, else the project directory.

**Two Crucible rules that matter here:**
- **Key ownership.** The schema's skip rule makes `[targets.*]` one namespace: a key holds one stack's entry, and
  an entry with no `framework` is rust's.
- **What the maven client refuses.** It does not skip a framework-less entry under its tier key: it reads the
  entry as its own and refuses it.

CR-MDB-099's declaration step (`init`, `agents`, `migrate`) writes bun, rust and, since CR-MDB-110, arduino. This
CR adds the Maven stacks, `java` and `quarkus`, to it.

## Rulings (user, 2026-12-10)

- **R1 — the tiers the project can run.** `init` and `migrate` declare unit, module, integration and regression
  always, plus e2e and bdd when the Maven directory's `pom.xml` declares a profile with that id.
- **R2 — a framework-less tier entry is Maven's when rust is not a stack.** A rust project with a Maven back end
  is rare; the usual pairing is a bun front end with a Maven back end. So, in a project whose stacks do not
  include rust, an existing `[targets.<tier>]` entry with no `framework` is Maven's, and is brought to the Maven
  shape. With rust among the stacks, it stays rust's, as the schema's skip rule says.

## Scope

### §S1 — Detection

1. **The Maven directory.**
   - It is the directory the root `.env`'s `CRUCIBLE_MAVEN_DIR` names, relative to the project root, when the value
     is set and non-empty; otherwise it is the root.
   - Only the root `.env`'s value is read. The client's `--maven-dir` flag and `$MVN_CRUCIBLE_MAVEN_DIR` are not
     visible to Model B.
   - `init` reads the target's root `.env` as it is before `init` writes it.
   - `init` carries a non-empty `CRUCIBLE_MAVEN_DIR` over into the root `.env` it writes, after the registry keys,
     as CR-MDB-110 does for `ARDUINO_CRUCIBLE_PROJECT_DIR`. It never adds the variable.
   - Some values are refused, with one follow-up naming the value and the reason. The follow-up says e2e and bdd
     were not looked for, and gives their two entries to add by hand. Nothing is read from the pom. The refused
     values are:
     - an absolute value;
     - one that resolves outside the project root;
     - one naming no directory;
     - one in double quotes, because the maven client reads the quotes as part of the path.
   - A committed `crucible.toml` must not depend on a machine-local path, so these refusals are a deliberate
     narrowing of what the client accepts.
2. **The tiers (R1).** Every project gets `unit`, `module`, `integration` and `regression`. It also gets `e2e`
   and `bdd` when `<Maven directory>/pom.xml` declares a `<profile>` whose `<id>` is that tier.
   - The pom is parsed as XML, namespace-agnostic, as the client parses it; no other pom is read.
   - A missing pom adds nothing.
   - A pom that cannot be read or does not parse gives one warning naming it, and adds nothing.
3. **The entry is the schema's.** `framework` and `console` are each the single value the installed schema's maven
   part lists for them. The step holds no copy.
   - A schema with no maven part, or one in which either field does not list exactly one value, gives a warning,
     and nothing Maven is declared.
4. **Key ownership.** A tier key is Maven's unless it already holds another stack's entry (§S1.5), or rust's step
   adds it in the same run. Either way, the key is left and is not passed to the writer.
   - Under `init` and `migrate`, which would declare the tier, Maven gives one follow-up naming the tier and the
     stack that holds it.
   - Under `agents`, which adds nothing, it gives no message.
   - Every key Maven passes to the writer is mapped to the maven stack in the writer's key-to-stack map, beside
     arduino's keys, never replacing them.
5. **What belongs to another stack.**
   - An entry naming another stack's framework is that stack's.
   - Under R2, a framework-less entry under one of the six tier keys is Maven's when the stacks do not include
     rust, and rust's when they do.
   - Any other framework-less entry is left, as rust's or, under the contract, arduino's.

### §S2 — The three verbs

1. **`init`** adds each §S1.2 tier with no entry to the root `crucible.toml` (the file `init` writes).
2. **`agents`** brings every existing Maven entry (§S1.5) to the schema's shape and adds no entry:
   - it removes the refused fields and sets a wrong or missing `framework` or `console`;
   - an entry already right is left byte for byte;
   - another stack's entry is left.
3. **`migrate`** detects as `init` does and upgrades as `agents` does.
   - It writes only into an existing `crucible.toml`. A missing file gets the existing follow-up holding the entries
     as TOML.
   - It asks before writing, as it does for the other stacks (CR-MDB-099 §S6); `--yes` writes without asking.
4. **The write discipline.**
   - Every read, check and question comes before the first write.
   - `--dry-run` writes nothing, and lists the planned file in `written`.
   - A refusal or a "no" leaves the file as it was.
   - A `crucible.toml` that does not parse gives one warning naming it, and is left and listed in `unchanged`.
   - A run with nothing to change lists `crucible.toml` in `unchanged`, for a Maven-only project as for rust.
   - An existing entry the writer cannot edit in place leaves the file unwritten, with the contract's follow-up.
5. **The envelope.** Its `declaration` key is present when the stacks include `java` or `quarkus`, as for bun, rust
   and arduino.
6. **The help.** The `agents --help` sentence naming the stacks whose declaration it brings up to date also names
   Maven's (`java`, `quarkus`).

### §S3 — The contract

`contracts/crucible-declaration.md` changes in three places:

- it gains a maven paragraph covering where the entry lives, its key, its fields, the refused fields, R1's tiers
  and R2;
- its "not written by this writer" line drops maven;
- its rule that an entry with no framework is rust's gains R2's exception.

## Acceptance criteria

- **AC1 (§S1.1–§S1.2, R1): the tiers declared.**
  - `init` on a `quarkus` project whose `pom.xml` declares the profiles `e2e`, `bdd` and `native` writes exactly
    `unit`, `module`, `integration`, `e2e`, `bdd` and `regression`. Each entry is exactly
    `framework = "surefire"` and `console = "surefire-console"`.
  - With no pom, or a pom without those profiles, it writes exactly `unit`, `module`, `integration` and
    `regression`.
  - A pom that does not parse, or cannot be read (for example a directory named `pom.xml`), also gives one warning
    naming it.
  - With `CRUCIBLE_MAVEN_DIR=backend` in the root `.env`, only `backend/pom.xml` is read. `init` writes a `.env`
    that still holds that line, and adds no such line to a `.env` that lacked it.
  - Each refused `CRUCIBLE_MAVEN_DIR` value gives one follow-up naming the value, and only the four tiers are
    written: an absolute value, one outside the root, one naming no directory, and a quoted one.
  - A `java` project is declared like a `quarkus` one.
- **AC2 (§S1.3): the schema decides the entry.**
  - A schema with no maven part gives a warning and declares nothing Maven, and so does one whose `console` lists
    two values.
  - A schema whose `console` is a different single value has that value written.
  - With no schema at all, a `quarkus` project's verb gives the remediation warning and carries `declaration`.
  - In each case the verb's `ok` is kept.
- **AC3 (§S1.4–§S1.5, R2): which entries are Maven's.**
  - **An `integration` entry that names rust's framework** (`framework = "nextest"`), with stacks `quarkus`:
    - `init` and `migrate` leave it, give one follow-up naming `integration` and rust, and give no warning;
    - `agents` leaves it with no message.
  - **A `unit` entry that has only `console`, with stacks `quarkus`:** `agents` turns it into exactly the Maven
    entry.
  - **The same `unit` entry, with stacks `rust,quarkus`:**
    - `agents` turns it into exactly `framework = "nextest"`, with its `console` removed, and gives no Maven
      follow-up;
    - `init` does the same, gives the Maven follow-up for `unit`, and adds `module`, `integration` and
      `regression`.
  - **A framework-less `[targets.default]`, with stacks `quarkus`:** it is left byte for byte.
  - **With stacks `bun,quarkus`:** `init` writes the `[bun]` table and the four Maven tiers in one
    `crucible.toml`.
  - **With stacks `arduino,quarkus` and the firmware at the root:** `agents` brings an arduino entry and a Maven
    entry, each holding refused fields, to their shapes in the same run.
  - **With stacks `rust,quarkus` and a nextest profile named `integration`:** `init` writes rust's
    `[targets.integration]`, and Maven gives the follow-up for `integration`.
- **AC4 (§S2.2): what `agents` does.**
  - It rewrites an entry with `framework = "surefire"`, `junit`, `stream` and `coverage` and no `console` to exactly
    the schema's entry.
  - An entry already right is left byte for byte, and no entry is added for a missing tier.
  - With stacks `quarkus`, an `agents` run with nothing to change lists `crucible.toml` in `unchanged`.
- **AC5 (§S2.3): what `migrate` does.**
  - Without `--yes` it asks before editing, and a "no" leaves the file unchanged and listed in `unchanged`.
  - `--yes` writes without asking.
  - A missing `crucible.toml` is not created, and gets a follow-up holding the entries as TOML.
- **AC6 (§S2.4): the write discipline.**
  - `--dry-run` writes nothing, and lists the planned file in `written`.
  - A `crucible.toml` that does not parse writes nothing, gives one warning naming it, and is listed in
    `unchanged`, under `agents` as under `init`.
  - `init` and `agents` never read stdin.
- **AC7 (§S2.5): the envelope.** Each verb's envelope carries `declaration` when the stacks include `java` or
  `quarkus` and `crucible.toml` can be read. It carries none when no stack is bun, rust, arduino, java or quarkus.
- **AC8 (§S2.6): the help.** `agents --help` names the Maven stacks in its declaration sentence.
- **AC9 (§S3, reviewed): the contract.** The contract's maven paragraph matches the installed schema's maven
  part, R1 and R2.
- **AC10 (conformance): Crucible's own check.**
  - A test loads the installed maven client through `~/.crucible/crucible-clients.json` (its `mvn` entry).
  - For each entry the step writes, the client's own check finds no fault and reads the entry as declared.
  - The test skips, naming the manifest, when the manifest, its entry or the file is absent.

## Non-goals

- The board's `surefire-console` health check, which is the client's job.
- Stack text: the java stack skill and the quarkus agent definitions do not change.
- The python declaration (CR-MDB-112).
  - Maven claims the bare tier keys here.
  - CR-MDB-112's gap analysis rules on python's precedence against them: labelled keys, or python first.
  - It also generalises §S1.4's same-run rule beyond rust.
- An existing `crucible.toml` that cannot be read as text. This is handled as CR-MDB-099 handles it for every
  stack.
