# CR-MDB-113 — What a chore is: a fix to what is not the system under test, on develop, with no branch

**Status:** PENDING. Filed 2026-11-27 as a seed by the user's rulings, on Crucible's #1697, split out of
CR-MDB-054's item 12. The user widened it the same day (#1699 and its correction #1700) and again on 2026-12-06
(#1839 §7 and its pruning note). It was narrowed 2026-12-08, when item 11 moved to CR-MDB-109 §S1.4. The spec
was written 2026-12-08 from the gap analysis and the user's two rulings there (below).
Pre-review: due — 8 points, and the gap analysis needed the user's rulings.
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

## Scope

### §S1 — `orchestration-common`: the chore, stated once

Orchestrator rules go in `orchestration-common` only (PRD D6, 2026-11-30). No other skill restates them or points
to them, except where §S2 states a skill's own facet.

1. **A new section, § Chores,** after § Commit + doc conventions. It states, in this order:
   1. **What a chore is.** A lightweight fix to what is not the system under test: test infrastructure,
      documentation, CI, build and infrastructure configuration, and repository scripts.
      - The system under test is what the project ships. It changes only through a CR, or a FIX cycle of the CR
        in flight.
      - When the boundary is unclear, the orchestrator asks the user.
   2. **How a chore is done.**
      - Committed directly on develop, never on any branch: no `chore/*` branch, no git flow branch, no merge
        step.
      - The commit's scope is `chore` (`test(chore): …`, `docs(chore): …`, `chore(…): …`), with no CR id.
      - The affected tests run through the project's Crucible client.
      - develop is pushed once no CI run is in progress, and the CI run is watched.
      - A chore has no plan, cycle, RED, GREEN, VERIFY, spec or `cr-close`, and it never enters the queue.
   3. **How a chore runs on the board.**
      - The orchestrator's own runs go under its own identity, bound to no cycle (§ Close-out's unbound runs).
      - An agent registers `--role report` with no cycle, under the id `chore-<YYYYMMDD>-<slug>-<ROLE>`, where
        ROLE names the agent type. It runs every test through the client under that id and unregisters last.
      - The board links a chore's run only by its id and its time.
   4. **Who does which chore.**
      - **The orchestrator itself** does a few lines of a test helper, a doc fix, or non-shipped CI and
        infrastructure scripts. This is the one exception to § Never author code, which still binds every CR
        phase.
      - **The stack's red agent, in its refactor mode under a chore brief,** refactors existing tests: tiers,
        fixtures, speed, de-flaking.
      - **A cull of tests** is three steps:
        1. the stack's verify agent surveys, read-only, listing each test, what it covers and why it is
           redundant;
        2. the user approves the list;
        3. the red agent deletes exactly that list, in slices when it is large.
      - The verify agent never edits, deletes or commits, in a chore as anywhere.
      - Agents that change files run one at a time.
   5. **The chore brief** names the agent's chore mode (§S3) and gives it:
      - the identity block and the `--role report` registration;
      - an explicit file allowlist, holding nothing the project ships;
      - the tests to delete, when the user approved a list.
   6. **After the agent:**
      - the orchestrator re-runs the affected tiers, or the full regression for a large change;
      - it pushes develop once no CI run is in progress, and watches CI;
      - it cleans the chore's scratch and `test-reports/<agent>`;
      - there is no VERIFY, gate or `cr-close`, unless the user asks for a review of a large cull.
   7. **The prune.** This is how a project removes the guard tests it already carries, as a chore on develop and
      never on a `feature/` branch.
      - The steps are §S1.1.4's cull:
        1. the verify agent's survey classifies each guard test by Crucible's classes, G1–G5:
           - list pins;
           - version, count or size pins;
           - source, AST or stylesheet checks;
           - prose or help pins;
           - repository or test-tree censuses;
        2. the survey gives each guard a disposition: delete, rewrite as a behaviour test, or move;
        3. the user approves the list;
        4. the red agent carries it out exactly.
      - A guard over code or data that still earns a place is loosened to presence or absence, never re-recorded.
2. **§ Never author code:** its first bullet gains the exception: "except the orchestrator's own chores (§ Chores)".
   The heading is unchanged.
3. **§ Workflow gates:** "Never skip RED — even for chores/lint" becomes: "Never skip RED in a CR's cycles: RED
   binds every RED→GREEN cycle, and a chore has none." The rest of the bullet stays: a compile failure is a RED;
   a refactor or an extraction has a real RED unless the user granted a refactor cycle.
4. **§ Commit + doc conventions:** "CR-coupled doc edits ride the feature branch; standalone docs commit to
   `develop`" becomes:
   - A change to the in-flight CR's own spec is committed on its feature branch and reaches develop when the
     feature finishes.
   - Docs for any other CR, the PRD or a DN are develop chores.
   - A spec edited before its `plan-file` is a develop chore, since the CR has no branch yet.
5. **§ Close-out:** a lapsed `**Status:**` flip, found after the merge, is repaired by a chore, checked against
   the board.

### §S2 — The other skills: each states its own facet

1. **`orchestration-track`:** the line "Design-first cycle ordering: implementation cycles before chores within
   the plan" is removed, since a chore has no plan.
2. **`git-workflow` § Branch Rules:** "NEVER commit directly to `develop`, `main`, or `master` — always use a
   feature branch" becomes:
   - never commit directly to `main` or `master`;
   - commit on develop only a chore or a doc that is not the in-flight CR's own spec;
   - every change to what the project ships goes on the feature branch git flow creates.

   § Branch protection's develop line gains "chores land here".
3. **`git-workflow` § Commit Conventions:**
   - The table gains the chore row: the kind as the type, `chore` as the scope, no CR id (`test(chore): …`,
     `docs(chore): …`, `chore(…): …`).
   - The format line `<prefix>: CR-CF-XXX` is reworded to `<type>(<scope>): <CR id> <description>`, the CR id
     present for CR work.
4. **`cr-authoring` § CR vs task becomes § CR vs chore.**
   - A CR changes what the project ships. It gets a spec, is filed on the board, and runs on its feature branch
     through RED, GREEN and VERIFY.
   - A chore fixes what is not the system under test, done as `orchestration-common` § Chores says. Dead code in
     the shipped code is a CR.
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

### §S3 — The agents: the chore modes

1. **The red template (`red.md.tmpl`),** beside Mode 3, gains **the chore brief.** When the brief is a chore's:
   - The agent registers `--role report` with no `--cycle`, under the brief's `chore-…-RED` id. This command
     takes the place of First Actions' RED registration, as the verify agent's pre-review mode does.
   - It works only in the brief's allowlist. A file the project ships stops the work: that change is a CR or a
     FIX cycle.
   - Every passing test still passes, and no assertion is weakened.
   - It deletes only the tests the user approved.
   - It runs the affected tiers before and after the change and accounts for the count change.
   - It commits on develop with the chore scope, and never pushes, branches or stashes.
   - It unregisters last.

   Mode 3's "or in a chore" points to it.
2. **The verify template (`verify.md.tmpl`),** beside § Spec pre-review mode, gains **§ Survey mode:**
   - a read-only survey for a cull or a prune, registered `--role report` with no `--cycle` under the brief's
     `chore-…-VERIFY` id;
   - for each test it lists the test, what it covers, its class (§S1.1.7) and its disposition, and why;
   - no runs beyond what the brief names, and nothing edited, deleted or committed;
   - the report goes to the orchestrator, for the user's approval.
3. **`sub-agent-procedure`:** the scope-discipline section gains one line: a chore brief replaces the cycle. The
   agent registers `--role report` and commits on develop as its definition's chore mode says.
4. **The generated definitions are re-rendered** (`generator/build.py build`), including the four tracked
   `.pi/agents/python-*` copies.
5. **No stack file changes,** except a red `[description]` that has to name the chore mode for the mode to be
   discoverable. The gap analysis found none needed, since CR-MDB-109's refactor-mode description already says
   "or in a chore".

### §S4 — Tests (PRD D6 2026-12-06: tests test features, never guard)

1. **`test_generator_role_contract`:** `EXTRA_ROLE_FLAGS = {"verify": ("report",)}` is an exact key set. It is
   loosened to presence and absence, with a `# MIGRATED at CR-MDB-113` note:
   - each role's template emits its own `--role <ROLE>`;
   - a `--role report` is allowed in any template only on a register command that binds no `--cycle`.
2. **`test_board_holds_the_queue` `test_cr_vs_task_names_filing_on_the_board`** pins the heading this CR renames.
   It is removed, not rewritten, with its note.
3. **Every other pin over a line this CR changes** is found by RED's grep and removed, not rewritten. A code or
   data check is kept.
4. **No new test module.**

## Acceptance Criteria

- [ ] **AC1 (§S1, §S2, reviewed, not tested).** Each item stands in the section named:
  - § Chores holds §S1.1.1–7 and appears once;
  - the lines §S1.2–5 and §S2.1–5 name are changed as stated;
  - no other skill restates § Chores;
  - "Never skip RED — even for chores", the Track's chores-in-the-plan line, and "always use a feature branch"
    for develop are gone.
- [ ] **AC2 (§S3, reviewed, not tested).** The rendered red and verify definitions carry the chore brief and the
  survey mode, each registering `--role report` with no `--cycle`. Mode 3 points to the chore brief. The
  procedure carries its line. `generator/build.py --check` is clean. The four `.pi/agents/python-*` copies match
  the render.
- [ ] **AC3 (§S4).** `test_generator_role_contract` accepts a red template that registers `--role report` with no
  `--cycle`, and still refuses:
  - a red template missing `--role RED`;
  - a `--role report` register line that binds `--cycle`.

  Each removed pin carries its `# MIGRATED at CR-MDB-113` note. The suite is green.
- [ ] **AC4 (hygiene).**
  - No shipped line names a CR id or an adopting project.
  - No runner is shown in a code span.
  - No AXI command is shown piped.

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
- **The `model-b` skill, `bootstrap`, `shutdown` and the stack files** carry no chore text. None changes.
- **No test pins** "chore", "commit directly", "Branch Rules", "Never skip RED", or `gap-analysis`'s Rule 16 or
  cost-dimension text.
- **The "Never author code" heading** is pinned in four modules, so it is kept unchanged.
- **The headings of the triage audit's destinations** are kept.
