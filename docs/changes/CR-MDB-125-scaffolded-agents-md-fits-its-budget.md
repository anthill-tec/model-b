# CR-MDB-125 — The scaffolded AGENTS.md fits its 100-line budget for every project

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-12 by the user's ruling on CR-MDB-124's VERIFY,
finding S1). Gap analysis and the spec happen in order when this CR starts.
**Type:** fix (the `init` render and its PRD criterion test)
**Priority:** P1 — release 1.0.0, wave 2, after CR-MDB-124 (board-authoritative: read `queue`).
**Depends on:** none.
**Labels:** init, prd-criteria
**Points:** 3 (orchestrator's filing estimate; the gap analysis re-measures it).
**Design reference:** PRD criterion 1 (the project `AGENTS.md` that `init` scaffolds is at most 100 lines).

## Context

CR-MDB-124's VERIFY rendered `init`'s `AGENTS.md` for eight stack, mode and shape combinations. Five stacks plus `java`
gives 101 lines, and 102 in a monorepo, on the branch and on its base alike. `test_prd_criteria`'s budget test measures
one combination (five stacks, `multi:3`), now exactly 100 lines, and its docstring is stale.

## Scope (seed)

1. **The render fits 100 lines** for every stack set, mode and project shape `init` accepts.
2. **The budget test measures the largest render** (every stack, the largest mode, a monorepo), not one combination,
   and its docstring says so.

## To measure at gap analysis

- Every combination's line count, and which sections grow with the stack count.
- What the render can say more briefly without losing a rule.
