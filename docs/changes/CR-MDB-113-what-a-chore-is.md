# CR-MDB-113 — What a chore is: a fix to what is not the system under test, on develop, with no branch

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-11-27 by the user's rulings, on Crucible's #1697;
split out of CR-MDB-054's item 12). Gap analysis and the spec happen in order when this CR starts.
Pre-review: due (the user's rulings were needed).
**Type:** workflow (skills and orchestration rules)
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
4. **The contradiction removed:** `orchestration-common`'s "Never skip RED — even for chores/lint" is reworded:
   RED binds every CR cycle, and a chore has none.
5. **The guards move with the text,** each named at gap analysis.

## To measure at gap analysis

- Every shipped line that defines, names or scopes a chore (`git grep -i chore` over `skills-src/`,
  `generator/`), and CR-MDB-054's item 1 (CI and release work), which item 12 qualified.
- Whether the git flow hook (CR-MDB-100) needs to know a chore commit on develop is allowed.
- The score (3 points filed) and the behaviour units.
