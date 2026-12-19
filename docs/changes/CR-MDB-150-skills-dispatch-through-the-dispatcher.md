# CR-MDB-150 — The skills dispatch through the dispatcher; Pi's own agent definitions retire

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-20 at the SCRUM, restructuring plan step 15). The
gap analysis writes the spec when this change request is taken up.
**Goal:** 5 (light to carry) and 6 (the harness that suits the project)
**Type:** feat (skills, agent definitions)
**Points:** 5, the plan's estimate; sized again at the gap analysis.
**Depends on:** CR-MDB-149 (board-authoritative: read `queue`)
**Labels:** dispatcher, skills, agents

## The need

- **Who has it:** every orchestrator, and every project Model B renders agent definitions into.
- **What happens today:** the skills dispatch role agents as Pi sub-agents, and `modelb-axi agents` renders Pi's own
  agent definitions into each project. Once the dispatcher starts every role agent, those are a second dispatch path.
- **Evidence:** `docs/research/DN-dispatcher-and-routing.md` § What the dispatcher is 3 (one dispatch path);
  goal 5's measure (the lines an orchestrator reads before a change request's first cycle).

## For the gap analysis

- The skills that dispatch: `orchestration-common` § Dispatching agents, the role definitions, `sub-agent-procedure`.
- What `init`, `agents` and `migrate` stop rendering, and what `migrate` removes from a governed project.
- Whether Mainline starts Tracks through the dispatcher is decided after stage one, with measurements; multi-track
  projects keep working.
