# CR-MDB-109 — Agent and orchestrator rules for Crucible 0.4.0: test tiers, the pyramid, and orchestration

**Status:** COMPLETED (plan 273, cycles 355–358; VERIFY 357 found F1–F4, F1, F2 and F4 fixed by the user's
ruling in FIX cycle 358 and F3 recorded in CR-MDB-113; pre-merge gate 4940 tests, 12,326 results, 0 failed, 1
pending; empty `HOME` 4940 tests, 12 skips, the home left empty; clean runner 4879 tests, 0 failed, 26 skips;
coverage 6463/6995, 92.4%, unchanged; merge approved by the user 2026-12-08). The spec was written 2026-12-08 from
the gap analysis and the user's four rulings. The spec pre-review's findings P1–P24 were folded the same day,
with four further rulings (5–8 below).

- **Filed** 2026-11-21 by the user's rulings of 2026-11-20 and 2026-11-21 on Crucible #1619 and #1622.
- **Widened:**
  - 2026-11-30 with Crucible's #1761;
  - 2026-12-05 with the rules-bind-as-written rule;
  - 2026-12-08 at gap analysis (rulings 3 and 4) and at the pre-review (rulings 6 and 7).
- **Pre-review: ran** 2026-12-08 (`CR-MDB-109-SPEC-REVIEW`). Verdict FOLD-FIRST.
  - P10 and P13–P15 were folded by the user's rulings, and the rest as the orchestrator's corrections.
  - P23's ordering is recorded as a board dependency: CR-MDB-083 waits for this CR.

**Type:** workflow (the generated agents' rules, the stack files, the orchestration references, four skills'
patch-CR lines)
**Priority:** P1 — release 1.0.0, wave 2 (board-authoritative: read `queue`).
**Depends on:** CR-MDB-108 (merged). CR-MDB-118 (merged) put the identity rule in `orchestration-common` §
Session lifecycle.
**Labels:** agents, templates, orchestration, testing
**Points:** 13. It was re-scored 2026-11-30 from 8 for #1761's lane rules. CR-MDB-113 item 11 was moved in at
gap analysis (2026-12-08), and the pre-review's rulings widened the CR further. The points are re-confirmed at
approval.
**Design reference:**

- PRD D6, amended:
  - 2026-11-20: the refactor cycle without RED;
  - 2026-11-21: one sub-agent at a time, and time order;
  - 2026-11-27: test refactors, by context;
  - 2026-11-30: lanes, and `orchestration-common` only;
  - 2026-12-05: the rules bind as written;
  - both 2026-12-06 amendments: tests test features, and the orchestrator's decisions and its own runs;
  - 2026-12-08: B6 and B8 for Model B's suite, and this CR's pre-review rulings;
- DN-multi-harness-deploy-model §D25 (stack- and tool-oriented, no project names) and §D26;
- Crucible #1619 (B4–B10, C11–C15), #1620, #1622, #1761, #1763 and #1839 §7.

## Context

Crucible's 0.4.0 test-isolation work produced rules for every project's agents and orchestrators (#1619
B4–B10 and C11–C15), shipped as stated in 0.4.0 (#1622). Crucible's #1761 added the lane rules after its
orchestrator opened a second CR while one was in flight. Model B owns the agent templates, the stack files and
the orchestration references, so the wording is Model B's.

**Measured 2026-12-08** (gap analysis and pre-review; baseline develop `db357c4`; 47 modules, 2276 tests, 5012
results, 0 failed):

- **The templates share no fragments:** only stack parameters are substituted, so a rule stated "once" is stated
  once in each definition it binds.
- **The four templates share an identical "Test tiers" section,** and each stack's `tier_guidance` follows it.
  - Its "a tier names the DEPENDENCY a test takes" line covers part of B5.
  - RED's "Test Quality Rules" and "Assertion Quality Rules" are where tests are written.
  - VERIFY's What You Do §6 lists test-quality findings.
  - FIX's "Test-quality / wiring oversight fixes" fixes them.
  - GREEN and FIX share "fix the mock".
  - GREEN never writes tests (its "Test Modification Rules").
- **python's stack file** declares its tiers through `crucible.toml`'s `[targets]` `start_dir` (CR-MDB-108), but
  five lines still assume a flat `tests/test_<feature>.py` layout:
  - `test_command`;
  - `tier_guidance`'s targeted-run line and its "no `tests/integration`" line;
  - the red and verify gotchas.
- **bun's** declares its tiers through `package.json` scripts the client runs by name. Its targeted-run line
  reports a hand-picked list as `unit`.
- **arduino** reports its ArduinoFake tests as `module`. arduino, rust and quarkus keep their switch set
  (#1619 B4).
- **The red agent has two modes:** new failing tests, and fixing broken compilation. Its "prove every test
  BOTH ways" rule is NON-NEGOTIABLE, so it cannot run a refactor without RED.
- **`orchestration-common`** has rules that the new rules supersede or meet:
  - § Cycle discipline:
    - "A cycle = ONE RED→GREEN unit" (L42);
    - "An interjecting CR waits until the running cycle is closed" (L51), which #1761 supersedes;
    - BACKFILL (L53);
  - "Never skip RED … A refactor or an extraction still has a real RED" (L138);
  - the client-verbs rule (L41);
  - "no suite re-run between phases" (L67);
  - § "Parallel agents in one tree", whose first bullet is "one agent per phase";
  - the integration gate (L88–L93);
  - the scratch line (L112);
  - "a gate whose output you will read runs in the foreground" (L143);
  - § Close-out's unbound-runs list.
- **Elsewhere:**
  - `orchestration-mainline` L19 (question economy) and L37 (the wiring gate at sign-off);
  - the patch-CR rule in `orchestration-mainline` L31, `orchestration-track` L29, `cr-authoring` L127 and
    `gap-analysis` L303;
  - `crucible` `SKILL.md` L159–163, which restates the orchestrator's one bound run.
- **The board's cycle kinds:** the released client's `plan-file` and `cycle-add` take `red-green`, `verify` and
  `fix`, and `cycle-done` takes only the cycle id. Nothing in the released surface ties a `red-green` cycle to a
  RED run.

**The user's rulings (2026-12-08):**

1. **B8 binds Model B's own suite** through the prune: its test-tree censuses, the duplicate-helper scan
   included, go in the prune chore after CR-MDB-113. This CR states the rule for the agents only.
2. **B6 binds Model B's own suite, and an installed tool is not operator state.**
   - A test that drives an installed tool and skips when it is absent takes a real dependency.
   - Its `--help` and flag pins are guards (G4) that the prune removes.
   - This CR changes none of Model B's tests for it.
3. **PRD D6 2026-12-06's two orchestrator rules go in `orchestration-common` through this CR:** the orchestrator
   decides minor corrections inside an approved spec, and its own runs never bind a TDD cycle.
4. **"Tests test features, never guard" (CR-MDB-113 item 11, #1839 §7) is stated here,** with B8 as its
   instance. CR-MDB-113 keeps items 12 and 13.
5. **P14, gates stay in the foreground.**
   - C11's idle rule names long background work such as a census or a long build, never a gate.
   - L143 gains: a gate may also run as a supervised background process that reports when it ends, never
     with a polling waiter.
6. **P15, a patch CR is filed and never held for.**
   - A scope change found mid-implementation is filed as a new CR ordered after its parent.
   - The parent is never held for it: it continues, or closes, under the lane rules.
   - This is reworded in the four places it appears, in this CR.
7. **P13, this CR adds the red agent's third mode, refactor.** CR-MDB-113's chore brief points to it.
8. **P10, the wiring gate needs a production-wiring test of whatever tier it earns.**
   - The test drives the real production wiring: entry point, then the new code, then the result.
   - An in-process test is `unit`.
   - A seam across a process, network or vendor boundary is proven by B7's one live module per feature.

## Scope

### §S1 — Tests: tiers, the pyramid, features not guards (the templates and stack files)

**Placement.** A stack-general rule is stated once in each definition it binds, in the sections the table below
names. A stack's own idiom goes in its stack file.

- **Names:** Crucible may be named as the workflow's tool. An adopting project, its services and CR ids are not
  named (DN §D25).
- **Untouched:** text this CR does not touch keeps its existing names (CR-MDB-084 owns arduino's).

| Rule | Where |
|---|---|
| B5 | the shared "Test tiers" section, all four templates (kept identical across stacks) |
| B6, B7, §S1.4 (with B8) | RED's "Test Quality Rules"; VERIFY's What You Do §6 as findings; FIX's "Test-quality / wiring oversight fixes" as the fix |
| B9 | RED, beside "Migrating existing tests" (not copied into other roles); VERIFY §6 as a finding; its first bullet also in GREEN's and FIX's "fix the mock" |
| B4, B10 | bun's and python's `tier_guidance` (B10 bun only), so they render into every role |
| Refactor mode | RED's description and procedure (§S1.8) |

1. **B5: what unit means.** A `unit` test:
   - starts no process;
   - opens no socket (an in-process fake on a loopback socket included);
   - waits on no real timer or sleep (any above 0 ms).

   A test that does any of these is not `unit`: it is `integration`, or a heavier tier the stack defines (its
   `module` included). A test module that imports an integration test module takes that module's tier. Plain
   helpers are lifted into helper modules, and a test case is never imported from another test module.
2. **B6: tests are self-contained and non-leaky.**
   - Each test, fixture or suite sets up and tears down its own configuration, services, files and caches.
   - A test never reads operator state:
     - the project's live root configuration and registry (its `.env`, the declaration that names a live
       service);
     - a user's package caches;
     - a development service.

     Configuration fixtures the project ships are not operator state.
   - A leak is never covered by provisioning in CI.
3. **B7: the pyramid.**
   - Unit tests use mocks or in-process fakes.
   - A live test-only service is for feature-level integration tests only, used sparingly: one module per
     feature, each stating the feature and why no fake can prove it.
4. **Tests test features, never guard** (ruling 4; #1839 §7; PRD D6 2026-12-06). A test exercises a feature of
   the system under test through its behaviour. Over the project's own artefacts, it never pins:
   - a file list, a version, or a count or size;
   - an exact key set;
   - the shape of source, rules or prose.

   The outputs of the system under test are asserted exactly, as the Assertion Quality Rules require.

   **B8:** no guard, scan or pin over the test tree, its layout or its helpers. Existing tests are refactored to
   conform. A criterion on docs, specs, comments or config text is reviewed, not tested. RED's "EVERY spec item
   … MUST have at least one BEHAVIOURAL test" becomes "every tested spec item". VERIFY reports a guard test as a
   finding.
5. **B9: demoting a live-service test to a fake.**
   - The fake answers in the real service's own shapes, refusal bodies exact.
   - The client half is asserted from the fake's request log and the result.
   - A fake answers only what a test scripts.
   - **For a service the project ships,** the service half is pinned first by a service-side test on the same
     route.
   - **For a vendor's service,** the fake's shapes come from recorded real responses, and B7's one live module
     per feature keeps the real proof.
6. **B4: tiers by directory** (arduino, rust and quarkus unchanged). A test's tier is the directory it sits in,
   never a classification of its source text; the start directory's last part is the tier's name.
   - **bun:** the declared tier scripts run `tests/unit`, `tests/integration` and `tests/e2e`.
   - **python:** the `[targets]` entries' start directories are `tests/<pkg>/unit` and
     `tests/<pkg>/integration`, where `<pkg>` is the project's import package.

     The five flat-layout lines follow:
     - `test_command`: a targeted run names a module under its tier's directory;
     - the targeted-run line;
     - the "no `tests/integration`" line;
     - the red and verify gotchas.
   - **A targeted run** (bun's hand-picked list, python's `--tests`) takes the tier of the directory its files
     sit in.
7. **B10: bun route tests reach the app in process.** A listening socket is used only for:
   - the listener itself;
   - streaming over a held connection;
   - the boot path;
   - a real browser;
   - a spawned client.

   GREEN keeps the app's request handler reachable without opening a socket.
8. **The red agent's refactor mode** (ruling 7). RED's description in each stack file gains a third mode, and
   `red.md.tmpl` states its procedure.
   - It refactors existing tests (moves, demotions, consolidation) inside a refactor cycle the user granted, or
     in a chore.
   - Every passing test still passes, and no assertion is weakened.
   - Counts are run before and after, and the change is accounted for.
   - "Prove every test BOTH ways" binds new failing tests, not this mode.

### §S2 — The orchestrator's rules (`orchestration-common`; the patch-CR lines)

**Placement (PRD D6, 2026-11-30, #1763).** Every rule here is written once in `orchestration-common`, in the
section named. No skill the orchestrator runs restates or points to it: bootstrap, shutdown, `crucible`,
`gap-analysis`, `cr-authoring` or any other. `orchestration-mainline` and `orchestration-track` are part of the
orchestrator's definition and may name their role's application of a rule.

1. **C11: one sub-agent at a time** (§ Parallel agents in one tree). Its first bullet, "one agent per phase",
   becomes:
   - one sub-agent at a time, never two at once;
   - never idle beside long background work, such as a census or a long build: one agent works beside it;
   - parallel agents only on the user's explicit grant (the section's remaining rules).

   § Cycle discipline's L50 already points to the section. Gates are not this rule's background work (ruling 5).
2. **The gate rule** (§ Workflow gates, L143, ruling 5). A gate whose output the orchestrator reads runs in the
   foreground, or as a supervised background process that reports when it ends, never with a polling waiter.
3. **C12** (the scratch line, L112): "anywhere in the repository tree, ignored directories included", and never a
   copy of a test file.
4. **C14** (§ Workflow gates). When tests are placed into tiers by measured cost, each module is also measured
   alone: a full-suite run can charge a cached fixture's cost to the wrong module.
5. **C15** (§ Session lifecycle). After a harness crash, the development servers, browser bridges, review
   servers and polls the session started are found by their working directory and torn down. They are then
   started again under the harness's process supervision, never as detached processes. Production is never
   touched.
6. **The lanes** (#1761; PRD D6, 2026-11-30).
   - **One CR in flight per lane** (§ Cycle discipline, replacing L51). A lane is a solo project or one track.
     The in-flight CR is merged, or closed through the board's verbs, before the next CR's branch or plan. A
     wave's order never interrupts it.
   - **The board's word** (L41, which keeps "client verbs, never the HTTP API"):
     - a board HOLD or refusal means stop and tell the user, never reason past it;
     - never the board's backend: no SQL, not even to read;
     - when no verb does what is needed, stop and tell the user.
   - **A ruling or finding that breaks the in-flight CR** (§ Cycle discipline): ask the user how to finish or
     close that CR within the workflow:
     - revise its spec on its branch and continue;
     - ship a reduced scope;
     - abort its plan through the board's verb, with the record the verb requires.

     Never start another CR.
   - **Only options the workflow defines** are put to the user; the orchestrator never invents a step and
     recommends it.
7. **A patch CR is filed, never held for** (ruling 6). A scope change found mid-implementation is filed as a new
   CR ordered after its parent, and the parent continues or closes under the lane rules. A defect against the
   CR's own contracts stays in the CR.
   - Reworded in `orchestration-mainline` L31, `orchestration-track` L29, `cr-authoring` L127 and
     `gap-analysis` L303, each stating its own step.
   - Their "holding the current CR while its patch CR lands" goes.
8. **The rules bind as written** (PRD D6, 2026-12-05), in a short new section after § Two-phase workflow.
   - The workflow's rules, the skills' instructions and the user's rulings are followed as written. They are
     never overridden, reinterpreted or worked around because it seems better, faster or more helpful.
   - Where a rule seems not to fit, the orchestrator stops and asks, and follows the rule meanwhile.
   - A broken rule is reported and repaired at once.
9. **The orchestrator decides what is its to decide** (PRD D6, 2026-12-06; ruling 3), in the same section.
   - **Its own call, reported after:** inside an approved spec, minor corrections, recorded in the spec or the
     commit:
     - an agent's extra cleanup;
     - a nearby line the same change makes false;
     - an existing guard moved or reversed within the spec's intent;
     - a tracked rendered copy kept in step with its source.
   - **The user's call:**
     - points, title or a criterion's intent;
     - a new or widened CR;
     - a conflict with a PRD or DN ruling;
     - a HOLD or refusal;
     - which VERIFY findings are fixed;
     - the merge sign-off, a coverage drop included;
     - destructive operations.
   - `orchestration-mainline` L19's question economy defers to this list.
10. **The orchestrator's own runs never bind a TDD cycle** (PRD D6, 2026-12-06; ruling 3).
    - **§ Close-out's unbound-runs line** gains "and the orchestrator's runs during a CR, which carry the release
      label".
    - **L67** gains "between a CR's cycles the orchestrator runs no suite". A gap analysis comes before the plan,
      so its re-baselines are not between cycles.
    - **`crucible` `SKILL.md` L159–163's restatement** is reduced to the client fact: a finished cycle frees its
      bindings, and the gate binds through its `--cycle`.
11. **The wiring gate** (L88–L93 and `orchestration-mainline` L37; ruling 8).
    - Every feature is wired into the call path and proven by a test that drives the real production wiring
      (entry point to new code to result), at whatever tier it earns.
    - A seam across a process, network or vendor boundary is proven by B7's one live module per feature.
    - The sign-off names that test.

### §S3 — The refactor cycle

1. **The orchestrator asks the user for a refactor cycle without RED** before `plan-file` (PRD D6, 2026-11-20
   and 2026-11-27).
   - It names the cycle and why the cycle adds no behaviour. Without the grant, RED comes before GREEN.
   - A standalone refactor of existing tests is a chore, never this cycle.
   - **Where:** § Cycle discipline, beside BACKFILL (L53). L42 gains the exception. L138's refactor sentence
     becomes: a refactor or an extraction has a real RED, unless the user granted a refactor cycle. L138's "even
     for chores" half stays for CR-MDB-113 item 9.
2. **The red agent runs it in refactor mode** (§S1.8), registered with `--role RED --cycle <id>`.
3. **On the board** it is a `red-green` cycle at `plan-file`, labelled `<label> (refactor)`. If the board
   refuses to close it, that is §S2.6's stop.

### §S4 — Re-render and guards

1. **The re-render.** `python3 generator/build.py build` re-renders the 20 definitions. The four tracked
   `.pi/agents/python-*` copies are kept in step.
2. **Prose guards that pin text this CR changes are removed, not rewritten,** each with a
   `# MIGRATED at CR-MDB-109` note (PRD D6, 2026-12-06). Measured at the pre-review:
   - **`test_generator_role_contract` (`GeneratorRoleContractS6bTest`):**
     - the bun tier-verb check and its bite test;
     - `test_s6b_preamble_names_the_fleet_uniform_tier_vocabulary`;
     - `test_s6b_preamble_does_not_name_a_stack_run_verb_in_place_of_the_vocabulary`;
     - `test_s6b_every_stack_names_the_tiers_it_cannot_honour`;
     - `test_s6b_no_stacks_tier_text_is_a_copy_of_anothers`.

     Each is removed whole where the changed text breaks it, and never narrowed to the untouched stacks.
   - **`test_stack_reference_material`:**
     - `BunTomlGeneralTest`'s real-file checks, the `BUN_TOML_RULES` `tier_guidance` rows;
     - `BunTomlInvocationCountTest`.
   - **`test_orchestration_acceptance_model`:**
     - `ParallelAgentsSectionTest` (`PARALLEL_RULES`);
     - `CycleDisciplineTest` (`CYCLE_DISCIPLINE_RULES`).
   - **`test_orchestration_rules_from_crucible`:**
     - `BoardThroughClientVerbsTest`;
     - the parallel-agents example check;
     - `PreMergeGateInsideTheLastCycleTest`'s close-out checks (`UNBOUND_ITEMS`);
     - the `crucible` "Who runs what" check (`S5_CRUCIBLE_WHO`).
   - **The patch-CR pins (ruling 6):**
     - `test_orchestrator_rule_triage` (`PATCH_CR_FILES`);
     - `test_board_holds_the_queue` (around L550).
   - **RED greps for the rest.**
3. **Kept:**
   - the code and data checks:
     - `test_s6b_each_stack_toml_declares_its_own_tier_guidance`;
     - `test_s6b_each_stacks_tier_guidance_renders_into_all_of_its_agents`;
     - `test_s6b_shared_preamble_is_identical_across_stacks`;
   - the `.pi/agents` byte-identity checks;
   - `generator/build.py --check`;
   - `test_pi_package`'s README byte-match.

## Acceptance criteria

1. **AC1 (reviewed, not tested).** The templates and stack files state §S1's rules as written, once in each
   definition each rule binds, in §S1's sections. No adopting project, service or CR id is named in the text
   this CR writes.
2. **AC2 (reviewed, not tested).** The orchestration references and the four patch-CR skills state §S2 and §S3
   as written.
   - Each orchestrator rule is in `orchestration-common` only.
   - The superseded lines are gone: L51, L42's and L138's refactor halves, the patch-CR hold, and `crucible`'s
     restatement.
3. **AC3.** `generator/build.py --check` is clean, the four tracked `.pi/agents/python-*` copies equal the render,
   and `pi-package/README.md`'s byte-match passes.
4. **AC4.** Every prose guard §S4 removes carries its note, and no code or data test is weakened.

**Test shape (PRD D6, 2026-12-06):**

- AC1 and AC2 are prose, reviewed by VERIFY against this spec, with no new test.
- AC3 is checked by the existing generator, byte-match and render checks.
- No new test module.

## Non-goals

- **Pruning Model B's own suite** (rulings 1 and 2): the prune chore after CR-MDB-113.
- **"Never skip RED, even for chores"** (L138's chore half) and the chore brief: CR-MDB-113 items 6, 8 and 9.
- **Each cycle tests only what it needs** (#1839 §10): CR-MDB-083, which waits for this CR on the board.
- **Python's `[targets]` details** beyond the directory convention: CR-MDB-099.
- **The names in untouched text:** arduino's (CR-MDB-084) and rust's `CR-CRU-111` reference.
- **Hermetic CI for adopting projects** (#1619 D, CR-CRU-263): requested separately for `workflows-src/` (#1621).
- **Client wording and identity:** CR-MDB-108 (merged) and CR-MDB-118 (merged).

## Cycle plan

1. **"Tests: tiers, pyramid, features, refactor mode (§S1, §S4)"** (`red-green`).
   - RED removes the prose guards on the template and stack text.
   - GREEN writes §S1 and re-renders.
2. **"Orchestration rules (§S2, §S3)"** (`red-green`).
   - RED removes the prose guards on the orchestration references and the patch-CR lines.
   - GREEN writes §S2 and §S3.
3. **VERIFY** (`verify`).
