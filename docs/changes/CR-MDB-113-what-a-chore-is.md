# CR-MDB-113 — What a chore is: a fix to what is not the system under test, on develop, with no branch

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-11-27 by the user's rulings, on Crucible's #1697;
split out of CR-MDB-054's item 12; widened the same day by the user, with Crucible's #1699 and
its correction #1700). Gap analysis and the spec happen in order when this CR starts.
Pre-review: due (the user's rulings were needed).
**Type:** workflow (skills, orchestration rules, the generated red and verify agents)
**Priority:** P1 — release 1.0.0, wave 2, after CR-MDB-109 (board-authoritative: read `queue`).
**Depends on:** none.
**Labels:** workflow, chore, git-workflow, orchestration
**Design reference:** PRD-model-b-rationalization D6 (amended 2026-11-27, superseding the 2026-11-08 "what a
chore is" where they differ; and 2026-11-21: requests are read in time order, the latest stands); Crucible #1544
and #1697; CR-MDB-054 item 12 (superseded).

## Context

The user ruled (2026-11-27, relayed by Crucible) that a chore never gets a branch, after an orchestrator made a
short-lived chore branch and fast-forwarded it into develop, and restated what a chore is. Model B's shipped
skills carry the older definition only in part, and one rule contradicts it.

## Scope (seed)

1. **What a chore is,** stated once: a lightweight fix to code that is not the system under test (test
   infrastructure, documentation, CI, build and infrastructure configuration, repository scripts). The system
   under test is what the project ships, and changes only through a CR or a FIX cycle of the CR in flight. When
   unsure, the orchestrator asks the user.
2. **How a chore is done:** directly on develop, never on any branch (no `chore/*`, no git flow branch, no
   merge step); the commit scope is `chore` (`test(chore): …`, `docs(chore): …`, `chore(…): …`), with no CR id;
   the affected tests run through the project's Crucible client; develop pushed once no CI run is in progress,
   and CI watched. No plan, cycles, RED/GREEN/VERIFY, spec or `cr-close`; it never enters the queue.
3. **The surfaces:** the `model-b` skill and `orchestration-common` (the workflow, the two-phase rule, the
   close-out's lapsed `Status` flip as a chore), `git-workflow` (the commit-type table and the branch rules: a
   chore is the one develop commit that is code), `cr-authoring` (CR versus chore).
   **A change to the in-flight CR's own spec** (user, 2026-11-30; PRD D6) is committed on its feature branch
   and reaches develop when the feature finishes; docs for any other CR, the PRD or a DN stay develop chores.
   It is an orchestrator rule, so it goes in `orchestration-common` only.
4. **How a chore runs (#1699):** no plan or cycle; the orchestrator's runs under its own id, project-scoped;
   an agent registers `--role report` with no cycle as `chore-<YYYYMMDD>-<slug>-<ROLE>`, runs through the
   client under that id and unregisters last; the board links a chore run only by its id and commit time.
5. **Who does which chore:** the orchestrator itself for a few lines of a test helper, a doc fix, or
   non-shipped CI and infrastructure scripts (the stated exception to "the orchestrator never authors code",
   which still binds every CR phase); the stack's red agent, with a chore brief, for refactoring existing
   tests; for a cull, a read-only verify-agent survey, the user's approval of the list, then the red agent
   deletes exactly that list, in slices when large. A read-only agent (the stack's verify agent) verifies or
   reviews work and never changes anything: in a chore, the survey before a cull or a review the user asks
   for; it never edits, deletes or commits (#1700).
6. **The chore brief** and the red agent's chore mode beside RED (and the verify agent's survey mode), in
   `generator/templates/` and the sub-agent procedure: identity and `register --role report`; an explicit file
   allowlist with nothing shipped; the invariants (passing tests still pass, no weakened assertion, only
   approved deletions, the cardinal test rule and the pyramid in full); before-and-after runs of the affected
   tiers with the count change accounted for; a commit on develop with the chore scope, never a push, branch
   or stash; agents that change files run one at a time.
7. **After the agent:** the orchestrator re-runs the affected tiers (the full regression for a large change),
   pushes once no CI run is in progress, watches CI, and cleans the chore's scratch and `test-reports/<agent>`;
   no VERIFY, gate or `cr-close` unless the user asks for a review of a large cull.
8. **Test refactors, by context:** a standalone refactor of existing tests is a chore; inside a CR's plan it
   is CR-MDB-109's refactor cycle without RED, on the user's grant.
9. **The contradiction removed:** `orchestration-common`'s "Never skip RED — even for chores/lint" is reworded:
   RED binds every CR cycle, and a chore has none.
10. **The guards move with the text,** each named at gap analysis; the generated definitions are re-rendered.

## To measure at gap analysis

- Every shipped line that defines, names or scopes a chore (`git grep -i chore` over `skills-src/`,
  `generator/`), and CR-MDB-054's item 1 (CI and release work), which item 12 qualified.
- Whether the git flow hook (CR-MDB-100) needs to know a chore commit on develop is allowed.
- The score (8 points, re-scored 2026-11-27 from 3 for #1699) and the behaviour units.
