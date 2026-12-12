# CR-MDB-125 — The scaffolded AGENTS.md fits its 100-line budget for every project

**Status:** COMPLETED (plan 297, cycles 459–461; VERIFY 460 APPROVE, S1 and N3 fixed by the user's ruling in FIX
cycle 461; the largest render measured at 95 lines; editable-install run and pre-merge gate 6014 tests, 17,015 results,
0 failed, 1 skip; empty `HOME` 6004 tests, 18 skips, the home left empty; clean runner 5938 tests, 0 failed, 34 skips;
coverage 9970/10718, 93.0%; merge approved by the user 2026-12-13). Specified 2026-12-13 from the seed filed 2026-12-12 (the user's ruling on CR-MDB-124's VERIFY,
finding S1). Pre-review: none — no trigger: wording merges in one render and its budget test.
**Type:** fix (the `init` render and its PRD criterion test)
**Priority:** P1 — release 1.0.0, wave 2 (board-authoritative: read `queue`).
**Depends on:** none.
**Labels:** init, prd-criteria
**Points:** 5 (the user's ruling at the gap analysis, 2026-12-13; 3 at filing).
**Design reference:** PRD criterion 1 (the project `AGENTS.md` that `init` scaffolds is at most 100 lines).

## Gap analysis (2026-12-13)

`init` measured in a sandbox, develop `eb4e96d`, with `--no-commit`:

| Stacks | solo | multi:3 |
|---|---|---|
| python | 77 | 78 |
| the five generated stacks | 99 | 100 |
| all six tokens (java added) | 101 | 102 |

A monorepo adds nothing. Each stack adds a Setup line, a skill-freeze line and capability-contract lines; the
contract writes one `crucible-client` line per stack, six identical lines when the verdicts agree.
`test_prd_criteria`'s budget test measures only the five stacks in `multi:3`, and its docstring's figures (47 and 48
lines, "roughly half its lines as margin") are stale.

**Rulings (user, 2026-12-13).**
- **R1:** merge two pairs of bullets and write the client lines as one when they agree; the largest render drops to
  95 lines.
- **R2:** 5 points.

## Scope

### §S1 — Shorter render

In `_render_agents_md`:
1. the "Run context" bullet joins the board bullet before it, as one bullet;
2. the two Sandesh identity bullets (`Sandesh project`, `Sandesh address`) become one bullet;
3. the capability contract writes one `crucible-client` line naming every stack whose client has the same verdict and
   remediation (`crucible-client` (arduino, bun, python clients, recommended): …), and a line per group when verdicts
   differ.

No rule is dropped: every fact the merged lines held stays in the render.

### §S2 — The budget test measures the largest render

`ScaffoldedAgentsMdLineBudgetTest` renders all six stack tokens in `multi:3` as a monorepo, the largest input `init`
accepts, and asserts at most 100 lines. Its docstring states that input and the measured figure.

## Acceptance criteria

- **AC1:** the largest render (six tokens, `multi:3`, monorepo) is at most 100 lines. Asserted by §S2's test.
- **AC2:** the merged bullets carry every fact the old ones did; the client line names every stack, and splits when
  two clients' verdicts differ. Asserted against the render.

## Test scope

`test_prd_criteria`, `test_scaffold`, `test_project_registry_schema`, `test_project_tools_setup`,
`test_init_tool_verdicts`, `test_init_sandesh_address_and_envrc`, every module that pins the `init`-rendered
`AGENTS.md`, the doc-gate modules `AGENTS.md` names, and `test_suite_hygiene`.

## Cycles

1. The shorter render and its budget test (§S1, §S2; AC1, AC2).
2. VERIFY.
