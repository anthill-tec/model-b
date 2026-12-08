# CR-MDB-113 — What a chore is: a fix to what is not the system under test, on develop, with no branch

**Status:** COMPLETED (plan 274, cycles 359–362; VERIFY 361 found F1–F4, all fixed by the user's ruling in FIX
cycle 362; pre-merge gate 4922 tests, 12,266 results, 0 failed, 1 pending; empty `HOME` 4922 tests, 12 skips, the
home left empty; clean runner 4861 tests, 0 failed, 26 skips; coverage 6463/6995, 92.4%, unchanged; merge approved
by the user 2026-12-08). Filed 2026-11-27 as a seed by the user's rulings, on Crucible's #1697, split out of
CR-MDB-054's item 12. The user widened it the same day (#1699 and its correction #1700) and again on 2026-12-06
(#1839 §7 and its pruning note). It was narrowed 2026-12-08, when item 11 moved to CR-MDB-109 §S1.4. The spec
was written 2026-12-08 from the gap analysis and the user's two rulings there (below).
Pre-review: ran — 8 points, and the gap analysis needed the user's rulings. Its findings P1–P14 were folded
2026-12-08, with three further rulings (3–5 below).
**Type:** workflow (skills, orchestration rules, the generated red and verify agents)
**Priority:** P1 — release 1.0.0, wave 2, after CR-MDB-109 (board-authoritative: read `queue`).
**Points:** 8 (13 before; user, 2026-12-08).
**Depends on:** none.
**Labels:** workflow, chore, git-workflow, orchestration, tests
**Design reference:** PRD-model-b-rationalization D6:

- the 2026-11-27 amendment, which supersedes the 2026-11-08 "what a chore is" where they differ;
- the 2026-11-30 amendment (the in-flight CR's own spec; orchestrator rules in `orchestration-common` only);
- the 2026-12-06 amendment (a chore stays on develop; tests test features);
- the 2026-12-08 amendments (CR-MDB-109's, and this CR's gap analysis).

Also Crucible #1697, #1699, #1700 and #1839 (§7, and its pruning note's G-classes); CR-MDB-109 §S1.4, §S1.8 and
§S3 (the refactor mode and the refactor cycle).

## Context

The user ruled (2026-11-27, relayed by Crucible) that a chore never gets a branch. The ruling followed an
orchestrator making a short-lived chore branch and fast-forwarding it into develop, and it restated what a chore
is. Model B's shipped text carries the older notion only in part, and four lines contradict it:

- `git-workflow`'s Branch Rules: "NEVER commit directly to `develop` … always use a feature branch".
- `orchestration-common` § Workflow gates: "Never skip RED — even for chores/lint".
- `orchestration-track`: "implementation cycles before chores within the plan" (a chore has no plan).
- `cr-authoring` § CR vs task: a "task" ("just do it") lists dead code, a change to what the project ships, which
  is a CR under the 2026-11-27 definition.

Measured at the gap analysis:

- `orchestration-common` never says how a chore runs, who does it, or that a lapsed close-out `**Status:**` flip
  is a chore.
- The red agent's refactor mode (CR-MDB-109) is usable "in a chore", but its First Actions register
  `--role RED --cycle <id>`, and a chore has no cycle (CR-MDB-109's VERIFY, F3).
- Two edits made by hand on 2026-11-22 to the installed `cr-authoring` and `gap-analysis` never reached
  `skills-src/`, so the next release would revert them.

### The user's rulings at the gap analysis (2026-12-08)

1. **This CR owns `git-workflow`'s "never commit directly to develop" line** and gives it its exceptions.
   CR-MDB-100's item 5 keeps only its hotfix and merge reconciliations.
2. **8 points** (13 before).

### The user's rulings at the spec pre-review (2026-12-08)

3. **A red CI after a chore** is repaired at once by a follow-up chore, or by a CR the user approves when the
   repair touches what the project ships; develop is never left red (P5).
4. **AC3 is reviewed, not tested,** for the role-contract helper: one data check over the rendered definitions
   stays, and the helper's own proof that `report` is VERIFY's alone is removed (P9).
5. **A non-test chore larger than a few lines** is put to the user each time, who decides: the orchestrator, a
   named agent under a chore brief, or a CR (P11).

## Scope

### §S1 — `orchestration-common`: the chore, stated once

Orchestrator rules go in `orchestration-common` only (PRD D6, 2026-11-30). No other skill restates them or points
to them, except where §S2 states a skill's own facet.

1. **A new section, § Chores,** after § Commit + doc conventions. It states, in this order:
   1. **What a chore is.** A lightweight fix to what is not the system under test: test infrastructure,
      documentation, CI, build and infrastructure configuration, and repository scripts.
      - The system under test is what the project ships. It changes only through a CR, or a FIX cycle of the CR
        in flight. Build configuration or a dependency the shipped artefact carries is part of it.
      - When the boundary is unclear, the orchestrator asks the user.
   2. **How a chore is done.**
      - Committed directly on develop, never on any branch: no `chore/*` branch, no git flow branch, no merge
        step.
      - The commit's scope is `chore` (`test(chore): …`, `docs(chore): …`, `chore(…): …`), with no CR id, except
        a docs chore on a CR's own spec, which names that CR.
      - The affected tests run through the project's Crucible client.
      - develop is pushed; where the project's CI runs on a develop push, it is pushed once no CI run is in
        progress, and the run is watched.
      - **A red CI after a chore** is repaired at once: by a follow-up chore, or by a CR the user approves when the
        repair touches what the project ships. develop is never left red.
      - A chore has no plan, cycle, RED, GREEN, VERIFY, spec or `cr-close`, and it never enters the queue.
   3. **When and where a chore runs.**
      - In the main tree with develop checked out, never in a CR's worktree or on its feature branch. With a CR in
        flight, it runs between that CR's agent dispatches, never while an agent works in the tree.
      - In multi mode, Mainline does the chore; a Track that needs one sends Mainline a request.
   4. **How a chore runs on the board.**
      - The orchestrator's own runs go under its own identity, bound to no cycle and carrying no release label:
        project-scoped, the client's no-cycle warning expected.
      - An agent registers `--role report` with no cycle, under the id `chore-<YYYYMMDD>-<slug>-<ROLE>`, where
        ROLE names the agent type. It runs every test through the client under that id and unregisters last.
      - The board links a chore's run only by its id and its time.
   5. **Who does which chore.**
      - **The orchestrator itself** does a few lines of a test helper, a doc fix, or a small change to non-shipped
        CI and infrastructure scripts. This is the one exception to § Never author code, which still binds every
        CR phase.
      - **A larger non-test chore** (a larger repository script, a CI or build rewrite) is put to the user, who
        decides: the orchestrator, a named agent under a chore brief, or a CR.
      - **The stack's red agent, under a chore brief,** refactors existing tests (tiers, fixtures, speed,
        de-flaking) in its refactor mode, and deletes the tests the user approved.
      - **A cull of tests** follows the prune's steps (item 8): the verify agent's read-only survey, the user's
        approval of the list, then the red agent deletes exactly that list, slice by slice. Before a test file is
        deleted or moved, every path-string reference to it (manifest entries, allowlists, structure checks) is
        found; a file left with no tests is deleted, never left as a tombstone.
      - The verify agent never edits, deletes or commits, in a chore as anywhere.
      - Agents that change files run one at a time.
   6. **The chore brief** names the agent's chore mode (§S3) and gives it:
      - the identity block and the `--role report` registration;
      - an explicit file allowlist, holding nothing the project ships;
      - the tests to delete or move, when the user approved a list;
      - the invariants it carries: every passing test still passes, no assertion weakened, only approved tests
        deleted, the cardinal test rule and the test pyramid in full.
   7. **After the agent:**
      - the orchestrator re-runs the affected tiers, or the full regression for a large change, plus every check
        the project's CI runs on them (a tier verdict included);
      - it pushes develop as item 2 says, and watches CI where it runs;
      - it cleans the chore's scratch and `test-reports/<agent>`;
      - there is no VERIFY, gate or `cr-close`, unless the user asks for a review of a large cull.
   8. **The prune.** This is how a project removes the guard tests it already carries, as a chore on develop and
      never on a `feature/` branch, by Crucible's steps, adopted unchanged:
      1. **Survey.** Read-only verify agents sweep the suite, sliced by tier and directory so each slice is read
         in full. Each guard test is classed:
         - G1: list pins;
         - G2: version, count or size pins;
         - G3: source, AST or stylesheet-text checks;
         - G4: prose or help pins;
         - G5: repository or test-tree censuses;
         - G6: exact-shape pins;
         - T: wrong tier;
         - B: duplicates.

         Each gets a proposed disposition: DELETE, REWRITE (naming the feature-level test that replaces it) or
         MOVE (naming the tier). A survey says which files it read in full and which only by search; unread files
         get a second pass before anything is removed.
      2. **Approval.** The orchestrator consolidates the slices into one index, with counts by class and
         disposition and the borderline cases listed apart with each survey's lean. The user approves the list.
         Nothing outside it is removed; a later finding goes back to the user.
      3. **Removal.** The red agent applies exactly the approved list, slice by slice, as item 5's cull. A REWRITE
         lands before the guard it replaces when that guard is the only coverage. A REWRITE that exposes a real
         defect is skipped, its guard stays, and the defect goes to the user as its own CR.

      A guard over code or data that still earns a place is loosened to presence or absence, never re-recorded.
2. **§ Never author code:** its first bullet gains the exception: "except the orchestrator's own chores (§ Chores)".
   The heading is unchanged.
3. **§ Workflow gates:** "Never skip RED — even for chores/lint" becomes: "Never skip RED in a CR's cycles: RED
   binds every RED→GREEN cycle, and a chore has none." The rest of the bullet stays: a compile failure is a RED;
   a refactor or an extraction has a real RED unless the user granted a refactor cycle.
4. **§ Commit + doc conventions:** "CR-coupled doc edits ride the feature branch; standalone docs commit to
   `develop`" becomes:
   - A change to a CR's own spec, once its branch exists, is committed on that branch (or, in multi mode, as the
     lane's rules say) and reaches develop when the feature finishes.
   - Before its branch exists, a CR's spec is a develop chore. Docs for a CR not in flight, the PRD or a DN are
     develop chores.
   - A CR in flight on another lane keeps the lane rules: Mainline never edits it on develop.
5. **§ Close-out:** a lapsed `**Status:**` flip, found after the merge, is repaired by a chore, checked against
   the board. The line "after the merge, touch zero docs for the shipped CR" gains "except a lapsed flip's repair
   (§ Chores)".

### §S2 — The other skills: each states its own facet

1. **`orchestration-track`:**
   - the line "Design-first cycle ordering: implementation cycles before chores within the plan" is removed,
     since a chore has no plan;
   - the "Cull / re-layer execution checklist" is narrowed to a production cull, a CR; a test cull is a chore
     Mainline runs (§S1.1.5), and the checklist's test-file rules move there.
2. **`git-workflow` § Branch Rules:** "NEVER commit directly to `develop`, `main`, or `master` — always use a
   feature branch" becomes:
   - never commit directly to `main` or `master`;
   - commit on develop only a chore, or a doc that is not an in-flight CR's own spec;
   - every change to what the project ships goes on the branch git flow creates for it: a feature branch, or the
     release or hotfix branch.

   § Branch protection's develop line gains "chores land here".
3. **`git-workflow` § Commit Conventions:**
   - The table gains the chore row: the kind as the type, `chore` as the scope, no CR id (`test(chore): …`,
     `docs(chore): …`, `chore(…): …`).
   - The format line `<prefix>: CR-CF-XXX` is reworded to `<type>(<scope>): <CR id> <description>`, the CR id
     present for CR work.
   - The `chore:`/`build:` "Version bumps, config, tooling" row and § Releases' `chore: bump version` example are
     reconciled: a version bump is release work on the release branch, neither a chore nor a CR.
4. **`cr-authoring` § CR vs task becomes § CR vs chore.**
   - A CR changes what the project ships. It gets a spec, is filed on the board, and runs on its feature branch
     through RED, GREEN and VERIFY.
   - A chore fixes what is not the system under test, done as `orchestration-common` § Chores says. Dead code,
     a dependency bump or build configuration in what the project ships is a CR.
   - The line keeps its "ask the user when unsure".
5. **The 2026-11-22 edits reach `skills-src/`.** The text is the installed copies', checked against PRD D6
   2026-12-06.
   - **`cr-authoring` § ACs are precise testing gates** gains: the SUT of every tested AC is production code that
     runs. An AC on docs, CHANGELOG, comments, specs, citation text or workflow and config text is marked
     **(reviewed, not tested)**; VERIFY reads it and no test is written for it. No AC is proved by a test of
     other tests.
   - **`gap-analysis` cost dimension:** "Volume that trips unrelated repo-wide guards" becomes "A criterion
     whose proof is a test of text". Such a criterion is reviewed, never tested, and marked
     `(reviewed, not tested)`.
   - **`gap-analysis` Rule 16** keeps its title. Its body becomes: for every production symbol the CR changes,
     find its other production callers and the behaviour tests that exercise them, and plan their migration in
     the cycle plan. Never plan a re-record of a text guard (citation counts, `path:line` pins, line budgets);
     where a project still carries one, deleting it is the fix. The field evidence about re-records is removed
     with it.

6. **The actor tables name the chore agent** (each skill's own facet): `crucible` § Identity and § Who runs
   what, and the `model-b` skill's role table, gain the chore agent, a `report` actor that registers with no
   cycle under `chore-<YYYYMMDD>-<slug>-<ROLE>` and ingests its runs.

### §S3 — The agents: the chore modes

1. **The red template (`red.md.tmpl`)** gains **the chore brief,** beside Mode 3.
   - **First Actions 1** is scoped to a CR's cycles. Its REQUIRED and 409 wording stay above the `--role RED`
     command.
   - **Under a chore brief, the agent:**
     - registers `--role report` with no `--cycle`, under the brief's `chore-…-RED` id. This command takes the
       place of the RED registration, as the verify agent's pre-review mode does;
     - asserts first that `git rev-parse --show-toplevel` is the main tree and the branch is `develop`, and stops
       otherwise;
     - works only in the brief's allowlist. A file the project ships stops the work: that change is a CR or a FIX
       cycle;
     - keeps every passing test passing, weakens no assertion, deletes only approved tests, and keeps the cardinal
       test rule and the pyramid in full;
     - runs the affected tiers before and after the change, and accounts for the count change;
     - commits on develop with the chore scope (`test(chore): …`), and never pushes, branches or stashes;
     - reports the before and after counts, the commit and each approved item done or skipped with why;
     - unregisters last.
   - **What does not bind it:** the CR spec steps (AC cross-check, indexing the spec, § Reading the CR), the RED
     commit form, and "the spec wins". The brief is its scope.
   - Mode 3's "or in a chore" points to it.
2. **The verify template (`verify.md.tmpl`)** gains **§ Survey mode,** beside § Spec pre-review mode. It is a
   read-only survey for a cull or a prune.
   - It registers `--role report` with no `--cycle`, under the brief's `chore-…-VERIFY` id, and asserts the main
     tree first.
   - It reads its slice in full and says which files it read in full and which only by search.
   - For each test it lists the test, what it covers, its class and disposition (§S1.1.8), and why.
   - It runs nothing beyond what the brief names, and edits, deletes and commits nothing.
   - **What does not bind it:** branch verification's First Actions 3–4, § Reading the CR, the targeted
     regression, the gate criteria and the verification report form.
   - Its report goes to the orchestrator, for the user's approval.
3. **`sub-agent-procedure`:**
   - **§ Worktree boundary** gains the chore exception, beside the pre-review's: a chore agent works in the main
     tree on develop, its first check asserting both, and stops otherwise.
   - **§ Scope discipline** gains: a chore brief replaces the cycle. The agent registers `--role report` and
     commits on develop as its definition's chore mode says.
   - **The `report` registration line** ("the spec pre-review") names the chore agent too, which ingests its runs.
   - **The refactor line** names the chore beside the refactor cycle.
4. **The generated definitions are re-rendered** (`generator/build.py build`), including the four tracked
   `.pi/agents/python-*` copies.
5. **No stack file changes,** except a red `[description]` that has to name the chore mode for the mode to be
   discoverable. The gap analysis found none needed, since CR-MDB-109's refactor-mode description already says
   "or in a chore".

### §S4 — Tests (PRD D6 2026-12-06: tests test features, never guard)

1. **`test_generator_role_contract`** (ruling 4): the helper's proof that `report` is VERIFY's alone (the
   `EXTRA_ROLE_FLAGS` exact key set and its detector proof) is removed, with a `# MIGRATED at CR-MDB-113` note.
   One data check over the rendered definitions stays:
   - each definition carries its own `--role <ROLE>`;
   - every `--role report` register command binds no `--cycle`.
2. **`test_board_holds_the_queue` `test_cr_vs_task_names_filing_on_the_board`** pins the heading this CR renames.
   It is removed, not rewritten, with its note.
3. **Every other pin over a line this CR changes** is found by RED's grep and removed, not rewritten. A code or
   data check is kept.
4. **No new test module.**

## Acceptance Criteria

- [ ] **AC1 (§S1, §S2, reviewed, not tested).** Each item stands in the section named:
  - § Chores holds §S1.1.1–8 and appears once;
  - the lines §S1.2–5 and §S2.1–6 name are changed as stated;
  - no other skill restates § Chores beyond its own facet;
  - "Never skip RED — even for chores", the Track's chores-in-the-plan line, and "always use a feature branch"
    for develop are gone.
- [ ] **AC2 (§S3, reviewed, not tested).**
  - The rendered red and verify definitions carry the chore brief and the survey mode, each registering
    `--role report` with no `--cycle`, asserting the main tree first, and stating what does not bind it.
  - Mode 3 points to the chore brief.
  - The procedure carries its four lines.
  - `generator/build.py --check` is clean, and the four `.pi/agents/python-*` copies match the render.
- [ ] **AC3 (§S4, reviewed, not tested; ruling 4).**
  - The data check over the rendered definitions stands and passes.
  - Each removed pin carries its `# MIGRATED at CR-MDB-113` note.
  - The suite is green.
- [ ] **AC4 (hygiene, reviewed).** For every line this CR adds or changes:
  - it names no CR id or adopting project;
  - it shows no runner in a code span;
  - it shows no AXI command piped.

## Non-goals

- **The git flow hook (CR-MDB-100).** A commit on develop is not among item 3's forbidden forms, so the hook needs
  nothing for chores. This is recorded for that CR's analysis.
- **The prune of Model B's own suite.** It is the chore after this CR merges (PRD D6 2026-12-07), and it needs
  CR-MDB-119 and the scoping first.
- **The refactor cycle inside a CR's plan,** and the statement of "tests test features" in the templates:
  CR-MDB-109's.
- **`code-health`'s "maintenance/cull CR":** dead production code is the system under test, so it is a CR.
- **Model B's `AGENTS.md`,** which is not shipped.

## Measured at the gap analysis

- Baseline: 75 modules (every module reading the surfaces, plus `test_suite_hygiene`), 3460 tests, 8721 results,
  0 failed.
- `git grep -i chore` over `skills-src/`, `generator/`, `hooks-src/`, `modelb_axi/`, `workflows-src/` and
  `scripts/`. It gave 18 lines. The chore-bearing ones:
  - `orchestration-common` L84 (CR-MDB-109's, kept);
  - L173;
  - `orchestration-track` L33;
  - `git-workflow`'s commit table;
  - `red.md.tmpl`'s Mode 3.

  The rest are other words, or a commit message.
- **`bootstrap`, `shutdown` and the stack files** carry no chore text, and none changes. The `model-b` skill's
  role table and `crucible`'s actor lists name `report` only as the pre-review (§S2.6, the pre-review's P12).
- **No test pins** "chore", "commit directly", "Branch Rules", "Never skip RED", or `gap-analysis`'s Rule 16 or
  cost-dimension text.
- **The "Never author code" heading** is pinned in four modules, so it is kept unchanged.
- **The headings of the triage audit's destinations** are kept.
