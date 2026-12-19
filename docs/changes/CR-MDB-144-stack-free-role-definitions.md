# CR-MDB-144 — Five stack-free role definitions, and one stack skill per stack

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-20 at the SCRUM, restructuring plan step 8). The
gap analysis writes the spec when this change request is taken up.
**Goal:** 1 (test first, reviewed independently) and 4 (tests in proportion)
**Type:** feat (generator, agent definitions)
**Points:** 8, the plan's estimate; sized again at the gap analysis.
**Depends on:** none (board-authoritative: read `queue`)
**Labels:** generator, agents, stack skills

## The need

- **Who has it:** every project Model B governs, and every role agent dispatched in one.
- **What happens today:** `generator/build.py` renders four role templates across five stacks into 20 definitions plus
  `general-purpose` (`generator/agents/`). About 71% of each definition is the same across stacks, so a rule
  changed once is changed twenty times. AUDIT, the role that replaces the spec pre-review (rule of building 9), has no
  definition. The templates still describe the spec pre-review, which the rewritten skills retired, and each
  definition links to a per-stack `crucible/references/<stack>.md` that is now only a pointer.
- **Evidence:** the critical review (`audits/2026-12-19-critical-review.md`, reviewer 1); override O1 of
  `docs/research/DN-restructuring-plan.md` (no per-stack role generation), consented 2026-12-19; decision 3 of the
  same plan (rendered output is no longer committed).

## For the gap analysis

- What a stack needs (its commands, its narrowest test selection, its hazards) lives once, in that stack's skill;
  the role definitions cite `sub-agent-procedure.md` and add only the role.
- The renders that read the templates: `modelb-axi init`, `modelb-axi agents`, `modelb-axi migrate`, and the
  tests of each.
- `generator/stacks/*.toml`'s `crucible_reference` and the routers under `skills-src/crucible/references/` go with
  the per-stack definitions.
- Rule of building 8: VERIFY and AUDIT run on a different model from the work they check.
