# CR-MDB-109 — Agent and orchestrator rules for Crucible 0.4.0: test tiers, the pyramid, and orchestration

**Status:** PENDING. The spec was written 2026-12-08 from the gap analysis and the user's four rulings.

- **Filed** 2026-11-21 by the user's rulings of 2026-11-20 and 2026-11-21 on Crucible #1619 and #1622.
- **Widened** 2026-11-30 with Crucible's #1761, 2026-12-05 with the rules-bind-as-written rule, and 2026-12-08 at gap analysis (rulings 3 and 4 below).
- **Pre-review:** due (13 points, and the user's rulings were needed).

**Type:** workflow (the generated agents' rules, the stack files, `orchestration-common`)
**Priority:** P1 — release 1.0.0, wave 2 (board-authoritative: read `queue`).
**Depends on:** CR-MDB-108 (merged). CR-MDB-118 (merged) put the identity rule in `orchestration-common` §
Session lifecycle, and this CR places the rest beside it.
**Labels:** agents, templates, orchestration, testing
**Points:** 13 (re-scored 2026-11-30 from 8 for #1761's lane rules; kept at 13 by the user at gap analysis,
2026-12-08, with CR-MDB-113 item 11 moved in).
**Design reference:**

- PRD D6, amended 2026-11-20 (the refactor cycle without RED), 2026-11-27 (test refactors by context),
  2026-11-30 (lanes; `orchestration-common` only), 2026-12-05 (the rules bind as written), and both 2026-12-06
  amendments (tests test features; the orchestrator's decisions and its own runs);
- DN-multi-harness-deploy-model §D25 (stack- and tool-oriented, no project names) and §D26;
- Crucible #1619 (B4–B10, C11–C15), #1620, #1622, #1761, #1763 and #1839 §7.

## Context

Crucible's 0.4.0 test-isolation work produced rules for every project's agents and orchestrators (#1619
B4–B10 and C11–C15), shipped as stated in 0.4.0 (#1622). Crucible's #1761 added the lane rules after its
orchestrator opened a second CR while one was in flight. Model B owns the agent templates, the stack files and
the orchestration references, so the wording is Model B's.

**Measured 2026-12-08** (gap analysis; baseline develop `db357c4`; 47 modules, 2276 tests, 5012 results, 0
failed):

- **The templates** (`generator/templates/{red,green,verify,fix}.md.tmpl`) share a "Test tiers" section.
  - Its "a tier names the DEPENDENCY a test takes" line covers part of B5.
  - Each stack's `tier_guidance` follows that section.
  - RED's "Test Quality Rules" and "Assertion Quality Rules", and the FIX and GREEN "fix the mock" sections,
    are where the test-writing rules live.
  - B6 has a partial statement in the sub-agent procedure ("a test leak is fixed at its source").
  - B7–B10 and #1839 §7 are stated nowhere.
- **The stack files:**
  - python's `tier_guidance` declares tiers through `crucible.toml`'s `[targets]` `start_dir` (CR-MDB-108);
  - bun's declares them through the `package.json` scripts;
  - arduino, rust and quarkus keep their switch set (#1619 B4).
- **`orchestration-common`:**
  - § Cycle discipline says "An interjecting CR waits until the running cycle is closed", which #1761
    supersedes.
  - § "Parallel agents in one tree" is the parallel rule; C11 makes it the exception.
  - § Worktree isolation says scratch goes to `/tmp` (C12 in part).
  - C13–C15, the lanes, the rules-as-written and the two 2026-12-06 rules are stated nowhere.
- **The board's cycle kinds:** the released client's `plan-file` and `cycle-add` take `red-green`, `verify` and
  `fix` only. There is no refactor kind (see §S3.3).

**The user's rulings (2026-12-08, gap analysis):**

1. **B8 binds Model B's own suite,** through the prune: its test-tree censuses (the duplicate-helper scan
   included) go in the prune chore after CR-MDB-113 (PRD D6, 2026-12-06). This CR states the rule for the
   agents only.
2. **B6 binds Model B's own suite; an installed tool is not operator state.**
   - A test that drives an installed tool (Crucible's clients, the `pi` CLI, pi-subagents, `sandesh`) and skips
     when it is absent takes a real dependency, so it belongs to the integration tier.
   - Its `--help` and flag pins are guards (G4) that the prune removes.
   - No test of Model B's changes in this CR.
3. **PRD D6 2026-12-06's two orchestrator rules go in `orchestration-common` through this CR:** the orchestrator
   decides minor corrections inside an approved spec, and its own test runs never bind a TDD cycle.
4. **This CR states "tests test features, never guard" (CR-MDB-113 item 11, #1839 §7),** with B8 as its
   instance, once in the templates. CR-MDB-113 drops item 11 and keeps items 12 and 13.

## Scope

### §S1 — Tests: tiers, the pyramid, features not guards (the templates and stack files)

Stack-general rules go once in the four templates. Each rule sits in the section that binds the role: RED's
test-writing sections, GREEN's and FIX's mock and test-modification sections, and VERIFY's "What You Do" as a
finding to report. A stack's own idiom goes in its stack file. No project name appears (DN §D25): the rules say
"a live service", never Crucible's board.

1. **B5, what unit means** (the shared tier section):
   - a `unit` test starts no process, opens no socket (an in-process fake on a loopback socket included) and
     waits on no real timer or sleep (any above 0 ms);
   - everything heavier is `integration`;
   - a test module that imports an integration test module is integration. Plain helpers are lifted into helper
     modules, and a test case is never imported from another test module.
2. **B6, tests are self-contained and non-leaky:**
   - each test, fixture or suite sets up and tears down its own configuration, services, files and caches;
   - a test never reads operator state: the project's own registry, configuration or `.env`, a user's caches, a
     development service;
   - a leak is never covered by provisioning in CI.

   The sub-agent procedure's test-leak line stays as it is.
3. **B7, the pyramid:**
   - unit tests use mocks or in-process fakes;
   - a live test-only service is for feature-level integration tests only, used sparingly: one module per
     feature, each stating the feature and why no fake can prove it.
4. **Tests test features, never guard (ruling 4; #1839 §7; PRD D6 2026-12-06).** A test exercises a feature of
   the system under test through its behaviour. It never pins:
   - a file list;
   - a version;
   - a count or size;
   - an exact key set;
   - the shape of source or prose.

   **B8:** no guard, scan or pin over the test tree, its layout or its helpers. Existing tests are refactored to
   conform. A criterion on docs, specs, comments or config text is reviewed, not tested. VERIFY reports a guard
   test as a finding.
5. **B9, demoting a live-service test to a fake:**
   - the fake answers in the real service's own shapes, refusal bodies exact;
   - the client half is asserted from the fake's request log and the result;
   - the service half is pinned first by a service-side test on the same route;
   - a fake answers only what a test scripts.
6. **B4, tiers by directory** (the stack files; arduino, rust and quarkus unchanged).
   - **bun:** the declared tier scripts run `tests/unit`, `tests/integration` and `tests/e2e`.
   - **python:** the `[targets]` entries' start directories are `tests/<pkg>/unit` and `tests/<pkg>/integration`.

   The tier is the directory a test sits in, never a classification of its source text.
7. **B10, bun route tests reach the app in process** (`bun.toml`). A listening socket is used only for:
   - the listener itself;
   - streaming over a held connection;
   - the boot path;
   - a real browser;
   - a spawned client.

### §S2 — The orchestrator's rules (`orchestration-common` only)

**Placement (PRD D6, 2026-11-30, #1763).** Every rule here is written once in `orchestration-common`, in the
section where the orchestrator meets it. No skill an orchestrator runs (bootstrap, shutdown, `crucible`,
`gap-analysis`, `cr-authoring` or any other) restates or points to it.

1. **C11, one sub-agent at a time:** never two at once, but never idle beside a background process (a census,
   a gate): one agent works beside it. "Parallel agents in one tree" stays as the exception the user grants
   explicitly. § Cycle discipline's "one phase may be split" line points to that exception.
2. **C12:** scratch never holds copies of test files anywhere inside the repository tree, ignored directories
   included.
3. **C13, the refactor cycle without RED:** see §S3.3.
4. **C14:** before a census-style placement, modules are measured alone too: a full-suite run can charge a
   cached fixture's cost to the wrong module.
5. **C15, after a harness crash:** orphaned services the session started (the board, a browser bridge, review
   servers, polls) are found by their working directory and torn down, then restarted supervised. Production is
   never touched.
6. **The lanes (#1761; PRD D6, 2026-11-30)** replace "An interjecting CR waits until the running cycle is
   closed".
   - **One CR in flight per lane** (a solo project, or one track): it is merged, or closed through the board's
     verbs, before the next CR's branch or plan. A wave's order never interrupts it.
   - **A board HOLD or refusal means stop:** tell the user, never reason past it. The board's refusal of a
     second open plan is named as one such stop.
   - **A ruling or finding that breaks the in-flight CR:** ask the user how to finish or close it within the
     workflow (revise its spec and continue, ship a reduced scope, abort its plan through the board's verb).
     Never start another CR.
   - **Only options the workflow defines** are put to the user.
   - **Never the board's backend:** no SQL, not even to read. When no verb does what is needed, stop and tell the
     user.
7. **The rules bind as written (PRD D6, 2026-12-05):**
   - the workflow's rules, the skills' instructions and the user's rulings are followed as written, never
     overridden, reinterpreted or worked around because it seems better, faster or more helpful;
   - where a rule seems not to fit, the orchestrator stops and asks, and follows the rule meanwhile;
   - a broken rule is reported and repaired at once.
8. **The orchestrator decides what is its to decide (PRD D6, 2026-12-06; ruling 3).**
   - **It decides itself, and reports after:** inside an approved spec, minor corrections are its own call,
     recorded in the spec or the commit:
     - an agent's extra cleanup;
     - a nearby line the same change makes false;
     - an existing guard moved or reversed within the spec's intent;
     - a tracked rendered copy kept in step with its source.
   - **The user decides:** points, title or a criterion's intent; a new or widened CR; a conflict with a PRD or
     DN ruling; a HOLD or refusal; which VERIFY findings are fixed; the merge sign-off (a coverage drop
     included); destructive operations.
9. **The orchestrator's own runs never bind a TDD cycle (PRD D6, 2026-12-06; ruling 3):**
   - its runs during a CR (baselines, doc gates) carry the release label;
   - the only run it binds to a cycle is the close-out's pre-merge gate on the plan's last cycle;
   - between a CR's cycles it runs no suite.

### §S3 — The refactor cycle and the stated exceptions

1. **The orchestrator asks for a refactor cycle without RED** before `plan-file` (PRD D6, 2026-11-20 and
   2026-11-27). It names the cycle and why the cycle adds no behaviour; without the user's grant, RED comes
   before GREEN.
   - A standalone refactor of existing tests is a chore (CR-MDB-113), never this cycle.
2. **The red agent does the refactor** inside the cycle, with every passing test still passing and no assertion
   weakened. Before-and-after counts are accounted for.
3. **How the cycle is filed on the board** is measured before `plan-file`, because the released client has no
   refactor kind. The rule names only what the board supports:
   - a `red-green` cycle with no RED run, if the board accepts closing it that way;
   - otherwise Crucible's own answer.

   The question goes to Crucible over Sandesh; its address was inactive at gap analysis. Without an answer, the
   rule says the cycle is filed as the board's `red-green` kind, and the pre-review confirms against the
   client's help.

### §S4 — Re-render and guards

1. `python3 generator/build.py build` re-renders the 20 definitions. The four tracked `.pi/agents/python-*`
   copies are kept in step.
2. **Prose guards** that pin text this CR changes are **removed, not rewritten**, each with a
   `# MIGRATED at CR-MDB-109` note (PRD D6, 2026-12-06). Found at gap analysis:
   - in `test_generator_role_contract` §S6b, the prose checks on bun's and python's `tier_guidance` (CR-MDB-056's
     tier-verb pin included, where the text changes);
   - in `test_orchestration_rules_from_crucible` and `test_orchestrator_references`, any pin on § Cycle
     discipline's L50–L51 or on § "Parallel agents in one tree".

   RED greps for the rest.
3. **Kept:**
   - code and data checks (each stack file still declares a non-empty `tier_guidance` that renders into its
     agents);
   - `generator/build.py --check`;
   - `test_pi_package`'s README byte-match.

## Acceptance criteria

1. **AC1 (reviewed, not tested).** The templates and stack files state §S1's rules as written there:
   - each rule once, in the section that binds the role;
   - no project name;
   - B4 and B10 in the stack files only.
2. **AC2 (reviewed, not tested).** `orchestration-common` states §S2 and §S3's rules once; no other skill
   restates or points to them. The superseded line is gone.
3. **AC3.** `generator/build.py --check` is clean; the four tracked `.pi/agents/python-*` copies equal the render;
   `pi-package/README.md`'s byte-match passes.
4. **AC4.** Every prose guard removed by §S4 carries its note; no code or data test is weakened.

**Test shape (PRD D6, 2026-12-06):**

- AC1 and AC2 are prose: reviewed by VERIFY against this spec, with no new test.
- AC3 is checked by the existing generator, byte-match and render checks.
- No new test module.

## Non-goals

- **Pruning Model B's own suite** (rulings 1 and 2): the prune chore after CR-MDB-113.
- **Each cycle tests only what it needs** (#1839 §10): CR-MDB-083.
- **Python's `[targets]` details** beyond the directory convention: CR-MDB-099.
- **Hermetic CI runs for adopting projects** (#1619 D, CR-CRU-263): requested separately for `workflows-src/`
  (#1621).
- **Client surface wording:** CR-MDB-108's (merged).
- **The identity and registration rules:** CR-MDB-118's (merged).

## Cycle plan

1. **"Tests: tiers, pyramid, features (§S1, §S4)"** (`red-green`). RED removes the prose guards on the
   template and stack text; GREEN writes §S1 and re-renders.
2. **"Orchestration rules (§S2, §S3)"** (`red-green`). RED removes the prose guards on `orchestration-common`;
   GREEN writes §S2 and §S3.
3. **VERIFY** (`verify`).
