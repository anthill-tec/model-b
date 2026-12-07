# CR-MDB-118 — The orchestrator's identity and registration: one environment variable, registered from bootstrap to shutdown

**Status:** PENDING — spec written 2026-12-07 from the gap analysis, with the user's four rulings (below).

- **Filed** 2026-12-06 by the user's rulings on Crucible's #1839 §1, §2, §4, §5 and §8, the workflow
  clarifications sent with Crucible 0.5.0.
- **Pre-review: due.** The CR changes the project registry's schema, what `init` writes, and the orchestrator's
  procedure.

**Type:** workflow (the registry schema, `init`, skills, orchestration rules, the generated agents)
**Priority:** P1 — release 1.0.0, wave 2 (board-authoritative: read `queue`).
**Depends on:** CR-MDB-108 (merged). Off the board: Crucible 0.5.0 installed locally (CR-CRU-294: an
orchestrator is never pruned, and a finished cycle frees its bindings).
**Labels:** workflow, orchestration, registry, scaffold, crucible, bootstrap, shutdown
**Points:** 5 (user, 2026-12-06; confirmed at the gap analysis, 2026-12-07).
**Design reference:**

- PRD D6, amended 2026-12-06 (the rulings) and 2026-12-07 (Model B's orchestrator follows them at once);
- Crucible #1839 §1, §2, §4, §5 and §8;
- CR-MDB-047 (`.envrc` and direnv's `dotenv`);
- CR-MDB-057 §S3 (the `project-meta` setup task);
- CR-MDB-074 (its services skill uses the variable);
- CR-MDB-082 (`migrate`, which renames the key in an existing project).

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
- The close-out in `orchestration-common`, and Model B's `AGENTS.md`, unregister and register again to clear the
  gate's cycle binding. So do the fix-cycle loop and the `crucible` skill's "stale cycle binding" rule.

**Measured 2026-12-07:**

- **Who reads and writes `ORCHESTRATOR_LABEL`:**
  - `modelb_axi/project_schema.toml` (its `[[key]]`, rule `orchestrator_label`, inputs `mode` and `PROJECT_TOKEN`);
  - `modelb_axi/scaffold.py` (`_orchestrator_label`, the `.env` it writes, the `AGENTS.md` and Setup text that
    name the label, the `project-meta` task registering it as `ORCHESTRATOR`);
  - `skills-src/bootstrap/SKILL.md` and `skills-src/shutdown/SKILL.md` (the Crucible own-run id);
  - `skills-src/model-b/SKILL.md` and `references/orchestration-track.md`;
  - Model B's `AGENTS.md` (the `.env` row);
  - PRD §2 and D6 (historical text, not changed);
  - the guards: `test_bootstrap_shutdown_registry`, `test_project_registry_schema`, `test_scaffold`.
- **What the installed Crucible clients read:** they never read either key as an id. `_crucible_hermetic.py`
  strips `WORKFLOW_ORCHESTRATOR` from a test run's environment, and the plan verbs' old `$WORKFLOW_ORCHESTRATOR`
  fallback is retired.
- **A Track's id** is derived by hand as `track<N>-<PROJECT_TOKEN>`. A Track already launches with its own
  `SANDESH_ADDRESS` (`env SANDESH_ADDRESS="Track <N> - <Project>" pi`).
- **`migrate` does not exist yet:** it is CR-MDB-082, in the same release.
- **Model B's own `.env`** (gitignored) has `ORCHESTRATOR_LABEL=vidushi-mdb`, and so does the umbrella's
  (`vidushi-roundhouse`). Both are local files.
- **Baseline:** the 13 affected modules ran 752 tests (1249 results), 0 failures, under release 1.0.0.

**The user's rulings (2026-12-07):**

1. **Model B's orchestrator follows D6 at once:** registered once per session, never re-registered before a
   verb, no unregister and register around a gate. A dropped registration is reported to the user. Recorded in
   PRD D6.
2. **A Track's id comes from the variable too,** set at launch beside its Sandesh address.
3. **A project whose `.env` lacks `WORKFLOW_ORCHESTRATOR`:** bootstrap stops and names the fix. It never carries
   or guesses a name.
   - CR-MDB-082's seed gains the rename, keeping the value.
   - Model B's own `.env` and the umbrella's are renamed by hand after the merge.
4. **One CR at 5 points:** two red-green cycles, then VERIFY.

## Scope

### §S1 — One key, `WORKFLOW_ORCHESTRATOR`

1. **The registry schema** names `WORKFLOW_ORCHESTRATOR` in place of `ORCHESTRATOR_LABEL`. The derivation, the
   inputs and the readers are the same; the description says every orchestrator uses the variable.
2. **What `init` writes:**
   - its `.env` carries `WORKFLOW_ORCHESTRATOR` (`vidushi-<token>` solo, `Mainline-<token>` multi);
   - the `AGENTS.md` it writes names the variable wherever it names the label;
   - its Setup section's `project-meta` task registers `"$WORKFLOW_ORCHESTRATOR"`;
   - in multi mode, the Track launch line sets both variables:
     `env WORKFLOW_ORCHESTRATOR=track<N>-<token> SANDESH_ADDRESS="Track <N> - <Project>" pi`.

   No `.env` it writes carries `ORCHESTRATOR_LABEL`.
3. **The skills that name the key:**
   - `bootstrap` and `shutdown`: the Crucible own-run id is `"$WORKFLOW_ORCHESTRATOR"` for every orchestrator,
     a Track's set at launch.
   - `model-b` and `orchestration-track`: the same.
   - Bootstrap stops, naming the fix, when the variable is unset (ruling 3).
   - The orchestrator uses `"$WORKFLOW_ORCHESTRATOR"` in every client call and never assumes or carries a name
     (#1839 §1).
4. **Model B's `AGENTS.md`** names the key in its `.env` row.

### §S2 — Registered from bootstrap to shutdown

1. **`bootstrap`** registers the orchestrator on Crucible: `register --agent "$WORKFLOW_ORCHESTRATOR" --role
   ORCHESTRATOR`, for Mainline, a Track and Solo alike. The Step 1 note is reversed.
2. **`shutdown`** unregisters it from Crucible as the session's last Crucible act.
3. **`orchestration-common`:**
   - the orchestrator stays registered for the whole session;
   - no re-registering before verbs;
   - no unregister and register around a gate or a cycle transition;
   - a board that drops a live orchestrator is a fault reported to the user, never worked around by
     registering again quietly (#1839 §2, §8);
   - Crucible 0.5.0 never prunes an orchestrator.
4. **The close-out drops its step 4** (unregister, then register). After the gate's `cycle-done`, the finished
   cycle frees the binding (CR-CRU-294), so the sign-off, merge and `cr-close` follow directly. The two
   fix-cycle loops lose their unregister and register in the same way.
5. **The `crucible` skill's "stale cycle binding" rule** says that Crucible 0.5.0 frees a finished cycle's
   bindings. The gate's binding needs no clearing.
6. **Model B's `AGENTS.md`'s close-out line** follows.

### §S3 — Agents register bound before they run

1. **The sub-agent procedure and the generated RED, GREEN, VERIFY and FIX definitions say:**
   - an agent registers bound to its cycle before it runs anything, and unregisters when done;
   - a client's implicit registration on a first heartbeat is a client fallback, not a workflow path (#1839 §4).

   The definitions are re-rendered with `generator/build.py`.
2. **CR-MDB-074's seed** already carries the services-skill note (#1839 §5). This CR provides the key it names,
   and nothing else changes there.

### §S4 — Guards

The guards that pin the old key or the old registration text move with the change:

- the `ORCHESTRATOR_LABEL` key lists and assertions in `test_bootstrap_shutdown_registry`,
  `test_project_registry_schema` and `test_scaffold`;
- any guard on the close-out's unregister and register, or on the Step 1 note.

Per PRD D6 (2026-12-06), a guard on code or data is loosened to presence and absence, with a
`# MIGRATED at CR-MDB-118` note. A guard that pins prose is removed, not rewritten.

## Acceptance criteria

- **AC1 (§S1.1–§S1.2).** `init` in solo and multi mode, into a sandboxed target, writes a `.env` holding
  `WORKFLOW_ORCHESTRATOR` with the mode's derived value, and no `ORCHESTRATOR_LABEL`.
  - The schema's entry for the key validates and drives that derivation.
  - In multi mode, the `AGENTS.md` it writes gives the Track launch line setting `WORKFLOW_ORCHESTRATOR`.
  - The Setup section's `project-meta` task names `"$WORKFLOW_ORCHESTRATOR"`.
- **AC2 (§S1.3–§S1.4, §S2, §S3.1) — reviewed, not tested** (PRD D6 2026-12-06). The skills, the references, the
  sub-agent procedure, the generated definitions and Model B's `AGENTS.md` say what §S1.3–§S3.1 say. No shipped
  skill names `ORCHESTRATOR_LABEL`, "register per-gate", or an unregister and register in the close-out.
- **AC3.** `generator/build.py --check` is clean after the re-render. `pi-package/README.md` passes its
  byte-match, if its source changed.

**Test shape (PRD D6, 2026-12-06):** AC1 is behaviour through `init` in sandboxed roots, checked for presence and
absence, never an exact key list. AC2 is reviewed; its prose guards are removed.

## Non-goals

- **Renaming the key in an existing project's `.env`:** CR-MDB-082's `migrate`, whose seed records it (ruling 3).
- **The services skill itself:** CR-MDB-074.
- **The orchestrator's board records filed under another id:** not rewritten.
- **Model B's own `.env` and the umbrella's `.env` and `AGENTS.md`:** renamed by the orchestrator after the merge.
  Model B's is local and gitignored; the umbrella's `AGENTS.md` changes in a root commit.

## Cycle plan

| # | Cycle | Kind | Covers |
| --- | --- | --- | --- |
| 1 | One key, `WORKFLOW_ORCHESTRATOR`: schema and `init` (§S1.1–§S1.2) | red-green | AC1 |
| 2 | The rules: skills, close-out, agents (§S1.3–§S1.4, §S2, §S3, §S4) | red-green | AC2, AC3 |
| 3 | Verify | verify | AC1–AC3 |
