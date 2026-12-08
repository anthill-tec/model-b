# CR-MDB-118 — The orchestrator's identity and registration: one environment variable, registered from bootstrap to shutdown

**Status:** COMPLETED (plan 272, cycles 351–354; VERIFY 353 found F1–F3, all fixed by the user's ruling in FIX
cycle 354; pre-merge gate 4967 tests, 12,370 results, 0 failed, 1 pending; empty `HOME` 4967 tests, 12 skips, the
home left empty; clean runner 4906 tests, 0 failed, 26 skips; coverage 6463/6995, 92.4%; merge approved by the
user 2026-12-08). Spec written 2026-12-07 from the gap analysis with the user's four rulings; the spec
pre-review's findings P1–P10 were folded the same day, with two further rulings (5 and 6 below).

- **Filed** 2026-12-06 by the user's rulings on Crucible's #1839 §1, §2, §4, §5 and §8, the workflow
  clarifications sent with Crucible 0.5.0.
- **Pre-review: ran** 2026-12-07 (`CR-MDB-118-SPEC-REVIEW`).
  - It found that Crucible 0.5.0 supports the design. A registered ORCHESTRATOR may be unbound, the gate binds an
    already-registered caller through its heartbeat, and the client's own remedy text says "a finished cycle
    frees its bindings … no unregister and no register".
  - P3 and P9 were folded by the user's rulings, and the rest as the orchestrator's corrections.

**Type:** workflow (the registry schema, `init`, skills, orchestration rules, the generated agents)
**Priority:** P1 — release 1.0.0, wave 2 (board-authoritative: read `queue`).
**Depends on:** CR-MDB-108 (merged). Off the board: Crucible 0.5.0 installed locally (CR-CRU-294: an
orchestrator is never pruned, and a finished cycle frees its bindings).
**Labels:** workflow, orchestration, registry, scaffold, crucible, bootstrap, shutdown
**Points:** 8. Filed at 5 (user, 2026-12-06); re-scored to 8 by the user at approval (2026-12-07) for the
surface the pre-review added: solo's direnv task, bootstrap's checks, the emergency unregister and more guards.
**Design reference:**

- PRD D6, amended 2026-12-06 (the rulings) and 2026-12-07 (Model B's orchestrator follows them at once);
- Crucible #1839 §1, §2, §4, §5 and §8;
- CR-MDB-047 (`.envrc` and direnv's `dotenv`);
- CR-MDB-057 §S3 (the `project-meta` setup task);
- DN-multi-harness-deploy-model §D20 (sandesh-pi's "in `./.env` but not exported" diagnostic);
- CR-MDB-074, CR-MDB-082, CR-MDB-106 and CR-MDB-109 (their seeds, amended with this spec).

## Context

**The mechanism.** Model B's dotenv mechanism exports a project's `.env` into every shell: `init` writes an
`.envrc` holding `dotenv`, and direnv loads it (CR-MDB-047). An orchestrator therefore has its identity at every
step as an environment variable.

**What went wrong.** The shipped texts disagree on the key. Crucible's orchestrator ran several CRs under a
carried name, and its board records for them are filed under the wrong id.

- Model B's registry schema, `init`'s `.env` and the `bootstrap` and `shutdown` skills call the key
  `ORCHESTRATOR_LABEL`.
- Crucible's `.env` exports `WORKFLOW_ORCHESTRATOR`.

**What the skills say about registration**, which Crucible 0.5.0 no longer needs:

- `bootstrap`'s Step 1 note says orchestrators "register per-gate, not necessarily at bootstrap".
- The close-out unregisters and registers again to clear the gate's cycle binding, and so do the fix-cycle loops,
  the `crucible` skill's "stale cycle binding" rule and Model B's `AGENTS.md`.

**Measured 2026-12-07:**

- **Who reads and writes `ORCHESTRATOR_LABEL`:**
  - `modelb_axi/project_schema.toml` (its `[[key]]`: rule `orchestrator_label`, inputs `mode` and
    `PROJECT_TOKEN`, scope `root+sub`);
  - `modelb_axi/scaffold.py`:
    - `_orchestrator_label`;
    - the root and sub-project `.env`;
    - the `AGENTS.md` identity line "Orchestrator label";
    - the Setup section's `project-meta` task;
    - the Sandesh and direnv task (multi mode only);
    - the Track launch line, which is rendered whenever a Sandesh project is set;
  - `skills-src/bootstrap/SKILL.md`, whose Step 0.5 key list and Fallback paragraph ("take the same value from
    the project's `AGENTS.md`") make it the own-run id;
  - `skills-src/shutdown/SKILL.md`;
  - `skills-src/model-b/SKILL.md` and `references/orchestration-track.md`;
  - Model B's `AGENTS.md`;
  - the guards (§S4).

  The registry gate `RegistryKeysDeclaredGateTest` fails any registry-shaped key a shipped surface names but the
  schema does not declare.
- **Name patterns in place of the variable:**
  - `crucible/SKILL.md`'s "Orchestrators: `<agent-type>-<project>` (e.g. `vidushi-<acronym>`)";
  - `model-b/SKILL.md`'s `vidushi-<projectshortname>` and `<agent-type>-<project>`;
  - `bootstrap` Step 1's Track relaunch line;
  - the twelve literal `vidushi-mdb` in Model B's `AGENTS.md`.
- **The installed Crucible clients** never read either key as an id. `_crucible_hermetic.py` strips
  `WORKFLOW_ORCHESTRATOR` from a test run's environment, so the schema's "Crucible stack clients" reader is wrong.
- **What a Track's session sees:** direnv exports the Mainline value into every session started in the project.
  A Track relies on its launch override, and bootstrap only warns today when the address disagrees.
- **Direnv in solo mode:** a solo project gets no direnv task, and the preflight lists direnv as "recommended".
- **The close-out's own references:**
  - its step 2 also re-registers with `--cycle` "where that verb takes no `--cycle`". Every gate verb takes
    `--cycle`; `gate-run` is the wave gate and binds nothing;
  - three cross-references count its steps: `orchestration-common` "steps 6 and 8", "steps 2–5 and 8", and
    `orchestration-track` "close-out steps 1–4".
- **What other seeds say:**
  - CR-MDB-074's seed has its services skill register the orchestrator;
  - CR-MDB-082's item 5 infers the mode from the old key's prefix;
  - CR-MDB-106's `project-create --agent <ORCHESTRATOR_LABEL>` registers the orchestrator at `init`;
  - CR-MDB-109 keeps the orchestrator rules in `orchestration-common` only.
- **`migrate` does not exist yet:** it is CR-MDB-082, in the same release.
- **Local `.env` files:** Model B's (gitignored) and the umbrella's carry the old key.
- **Baseline:** the 13 affected modules ran 752 tests (1249 results), 0 failures, under release 1.0.0.

**The user's rulings (2026-12-07):**

1. **Model B's orchestrator follows D6 at once:** registered once per session, never re-registered before a
   verb, no unregister and register around a gate. A dropped registration is reported to the user. Recorded in
   PRD D6.
2. **A Track's id comes from the variable too,** set at launch beside its Sandesh address.
3. **A project whose `.env` lacks `WORKFLOW_ORCHESTRATOR`:** bootstrap stops and names the fix. It never carries
   or guesses a name.
   - CR-MDB-082's seed gains the rename.
   - Model B's own `.env` and the umbrella's are renamed by hand after the merge.
4. **One CR:** two red-green cycles, then VERIFY.
5. **Solo projects get the direnv setup task too** (pre-review P3). direnv stays "recommended" in the preflight.
6. **Bootstrap registers and shutdown unregisters the orchestrator** (pre-review P9). CR-MDB-074's services skill
   never does either; it uses the variable only where a service needs the id.

## Scope

### §S1 — One key, `WORKFLOW_ORCHESTRATOR`

1. **The registry schema** names `WORKFLOW_ORCHESTRATOR` in place of `ORCHESTRATOR_LABEL`, with the same
   derivation, inputs and scope.
   - Its description says every orchestrator uses the variable.
   - Its readers list the skills and `init`'s Setup task, not the Crucible clients.
2. **What `init` writes:**
   - **The `.env`:** the root and every sub-project `.env` carry `WORKFLOW_ORCHESTRATOR` (`vidushi-<token>` solo,
     `Mainline-<token>` multi; a sub-project carries the root's value). No `.env` it writes carries
     `ORCHESTRATOR_LABEL`.
   - **The `AGENTS.md`:** its identity line names the variable and its value.
   - **The Setup section:**
     - the `project-meta` task registers `"$WORKFLOW_ORCHESTRATOR"`;
     - in **every** mode it carries the direnv task: install direnv, `direnv allow` (ruling 5).
   - **The Track launch line,** wherever it is rendered:
     `env WORKFLOW_ORCHESTRATOR=track<N>-<token> SANDESH_ADDRESS="Track <N> - <Project>" pi`.
3. **The name everywhere else:**
   - **Shipped skills:** they carry the new key wherever they name the old one:
     - `bootstrap` Step 0.5 and the Step 1 relaunch line;
     - `shutdown`;
     - `model-b`'s naming lines;
     - `orchestration-track`;
     - `crucible/SKILL.md`'s orchestrator-id line.

     No shipped surface names a name pattern in its place.
   - **The rule** "the orchestrator uses `"$WORKFLOW_ORCHESTRATOR"` in every client and Sandesh call and never
     assumes or carries a name" (#1839 §1) lives once in `orchestration-common` (CR-MDB-109's placement).
     `bootstrap` and `shutdown` only do the steps.
4. **What bootstrap does about the variable** (rulings 2 and 3; pre-review P2–P4).
   - It removes the Fallback that takes the value from `AGENTS.md` or asks for it, for this key.
   - It stops, never registering, in three cases, each with its own fix text:
     - **the `.env` lacks the key:** "the project's `.env` must carry `WORKFLOW_ORCHESTRATOR`: rename the old
       orchestrator key, or run a later Model B release's migrate";
     - **the `.env` holds it but the shell does not:** "direnv has not loaded `.env`: `direnv allow`, or relaunch
       from the project";
     - **the role is Track N but the variable is not `track<N>-<PROJECT_TOKEN>`:** the relaunch line.

   No shipped skill names the old key.
5. **Model B's `AGENTS.md`:**
   - its `.env` row names the new key;
   - its commands use `"$WORKFLOW_ORCHESTRATOR"` in place of the literal `vidushi-mdb`, including the
     `test-reports/<id>/` paths.

   The identity statement keeps the value.

### §S2 — Registered from bootstrap to shutdown

1. **`bootstrap`** registers the orchestrator on Crucible: `register --agent "$WORKFLOW_ORCHESTRATOR" --role
   ORCHESTRATOR`, for Mainline, a Track and Solo alike (ruling 6).
   - `register` is an upsert, so an existing row under that id is the session's own.
   - The Step 1 note is reversed.
2. **`shutdown`** unregisters it from Crucible as the session's last Crucible act. The emergency path does so
   best-effort, so a crashed or retired lane leaves no row it could have removed.
3. **`orchestration-common`:**
   - the orchestrator stays registered for the whole session;
   - no re-registering before verbs;
   - no unregister and register around a gate or a cycle transition;
   - a board that drops a live orchestrator is a fault reported to the user, never worked around by
     registering again quietly (#1839 §2, §8);
   - Crucible 0.5.0 never prunes an orchestrator.
4. **The close-out:**
   - **Step 4 is dropped** (unregister, then register). After the gate's `cycle-done`, the finished cycle frees
     the binding (CR-CRU-294), so the sign-off, merge and `cr-close` follow directly.
   - **Step 2 loses its "where that verb takes no `--cycle`, first `register --cycle`" bullet:** every gate verb
     passes `--cycle`.
   - **The two fix-cycle loops** lose their unregister and register.
   - **The three cross-references** that count close-out steps follow the renumbering.
5. **The `crucible` skill's "stale cycle binding" rule** says that Crucible 0.5.0 frees a finished cycle's
   bindings. The gate's binding needs no clearing.
6. **Model B's `AGENTS.md`'s close-out line** follows.

### §S3 — Agents register bound before they run

1. **The sub-agent procedure and the generated RED, GREEN, VERIFY and FIX definitions say:**
   - an agent registers bound to its cycle before it runs anything, and unregisters when done;
   - a client's implicit registration on a first heartbeat is a client fallback, not a workflow path (#1839 §4).

   The procedure's "Heartbeat ~every 2 min" line follows the `crucible-register` bundle: liveness comes through
   run ingests, with no ping loop. The definitions are re-rendered with `generator/build.py`.
2. **CR-MDB-074, CR-MDB-082 and CR-MDB-106's seeds** are amended by the orchestrator's develop chore filed with
   this spec, not by this CR (rulings 3 and 6).

### §S4 — Guards

The guards that pin the old key, the old name forms or the old registration text move with the change.

**Code and data guards (cycle 1).** Each is loosened to presence and absence, with a `# MIGRATED at CR-MDB-118`
note:

- `test_project_registry_schema`: the key list, the derivation test and the sub-project scope test;
- `test_bootstrap_shutdown_registry`: `IDENTITY_KEYS` and the key checks;
- `test_scaffold`;
- `test_init_sandesh_address_and_envrc`: `TRACK_LAUNCH_RE`;
- `test_project_setup_section`: the Setup text it parses as data.

**Prose guards (cycle 2).** Each is **removed, not rewritten** (PRD D6, 2026-12-06):

- `test_orchestration_rules_from_crucible`: `CLOSE_OUT_ORDER`;
- `test_ambient_manifest_discovery`: `_BINDING_BULLET`;
- `test_coverage_gate`: `GOOD_RULES`;
- `test_watcher_launch_supervision`: the relaunch text;
- the skills' key and Step 1 note checks in `test_bootstrap_shutdown_registry`.

The close-out's order is then reviewed under AC2.

## Acceptance criteria

- **AC1 (§S1.1, §S1.2).** `init` into a sandboxed target, in solo, multi and monorepo mode, writes:
  - a root `.env`, and every sub-project `.env`, holding `WORKFLOW_ORCHESTRATOR` with the mode's derived value
    and no `ORCHESTRATOR_LABEL`;
  - an `AGENTS.md` whose identity line names the variable;
  - a Setup section whose `project-meta` task names `"$WORKFLOW_ORCHESTRATOR"`, and which carries the direnv task
    in every mode;
  - wherever a Track launch line is rendered, one that sets `WORKFLOW_ORCHESTRATOR`.

  The schema's entry for the key validates and drives the derivation, and the registry gate passes.
- **AC2 (§S1.3–§S1.5, §S2, §S3.1) — reviewed, not tested** (PRD D6 2026-12-06):
  - the skills, the references, the sub-agent procedure, the generated definitions and Model B's `AGENTS.md`
    say what §S1.3–§S3.1 say;
  - no shipped surface names `ORCHESTRATOR_LABEL`, "register per-gate", or an unregister and register in the
    close-out or its fix loops;
  - the close-out's cross-references count its steps correctly.
- **AC3.** `generator/build.py --check` is clean after the re-render. `pi-package/README.md` passes its
  byte-match, if its source changed.

**Test shape (PRD D6, 2026-12-06):** AC1 is behaviour through `init` in sandboxed roots, checked for presence and
absence, never an exact key list. AC2 is reviewed; its prose guards are removed.

## Non-goals

- **Renaming the key in an existing project's `.env`, and re-mirroring its board metadata:** CR-MDB-082's
  `migrate`, whose seed records both (ruling 3).
- **The services skill itself:** CR-MDB-074, which neither registers nor unregisters (ruling 6).
- **`project-create`'s registration at `init`:** CR-MDB-106, whose seed takes the new key.
- **The orchestrator's board records filed under another id:** not rewritten.
- **`crucible-register`'s decay text** ("stale → offline → removed"), now wrong for an orchestrator. It is an
  imported bundle, so it goes to Crucible's doc-sync through the release notice.
- **Model B's own `.env` and the umbrella's `.env` and `AGENTS.md`:** renamed by the orchestrator after the merge.
  Model B's is local and gitignored; the umbrella's `AGENTS.md` changes in a root commit.

## Cycle plan

| # | Cycle | Kind | Covers |
| --- | --- | --- | --- |
| 1 | One key: schema, `init`, the name in every shipped surface, the code and data guards (§S1.1–§S1.3, §S4's first list) | red-green | AC1 |
| 2 | The rules: bootstrap's checks, registration, close-out, agents, Model B's `AGENTS.md`, the prose guards (§S1.4–§S1.5, §S2, §S3, §S4's second list) | red-green | AC2, AC3 |
| 3 | Verify | verify | AC1–AC3 |
