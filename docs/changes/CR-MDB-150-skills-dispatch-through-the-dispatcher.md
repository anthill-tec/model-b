# CR-MDB-150 — The skills dispatch through the dispatcher; Pi's own agent definitions retire

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-20 at the SCRUM, restructuring plan step 15). The
gap analysis writes the spec when this change request is taken up.
**Goal:** 5 (light to carry) and 6 (the harness that suits the project)
**Type:** feat (skills, agent definitions)
**Points:** 5, the plan's estimate; sized again at the gap analysis.
**Depends on:** CR-MDB-149 (board-authoritative: read `queue`)
**Labels:** dispatcher, skills, agents

## Gap analysis

**Analysed:** 2026-12-29, develop at cbde6b8. **Goal:** 5 (light to carry: one dispatch path) and 6. **Ruled by Mainline -
Genesis, the user's delegate for design: G1(a) with a readiness check (Sandesh #3560).**

**As ruled.**

- **An existing project switches only when it is ready:** routing validated for every required role, and the
  dispatcher usable. A file that merely exists is not enough. Until then its working path stays, Pi sub-agents and
  the reporting instructions that go with them, and `agents` and `migrate` show why and name `modelb-axi routing`.
- **The switch is one step:** the launch procedure, who writes the session, and the managed definitions change
  together. Edited or unowned files and `general-purpose` are kept; a conflict is raised before anything is removed.
- **Once switched,** a missing or invalid routing refuses the dispatch (CR-MDB-146's ruling), never falling back. A new
  project with no routing gets setup guidance, not an invented default.
- The project's test-run writer, today's Track start and the rule that `migrate` is not run on Model B are kept.

**To verify:** `--dry-run`; `migrate` run twice; a switch interrupted half-way; an invalid configuration before and
after the switch; no session written twice.

| Entry point | File and symbol | Today | Intended |
|---|---|---|---|
| Dispatching agents | `skills-src/model-b/references/orchestration-common.md` § Dispatching agents | The brief opens with an identity block whose step 1 is the exact `register` command; the agent starts as a Pi sub-agent | Role agents start through `modelb-axi dispatch`; the brief's identity block keeps the agent's id and cycle and drops the `register` step (Genesis #3553: only the duplicate session reporting goes) |
| The sub-agent procedure | `skills-src/model-b/references/sub-agent-procedure.md` § Crucible: register first, unregister last | Every agent registers and unregisters | A dispatched agent neither registers nor unregisters; its test runs still go through the stack's client under its id and cycle (the project's chosen test-run writer) |
| The role sources | CR-MDB-144's five, rendered as Pi definitions | The Pi definitions are what Pi's sub-agent tool starts | The dispatcher's first prompt carries them; Pi definitions are no longer rendered |
| The renders | `modelb_axi/agents.py` `render_project`; `scaffold.py` `run_init`, `run_agents`, `run_migrate` | Write the role definitions into the project's Pi directory | Write none; `agents` and `migrate` remove the role definitions they wrote, keeping a hand-edited one and reporting the conflict (Genesis #3535) (G1) |
| `general-purpose` | `generator/templates/general-purpose.tmpl` | A sub-agent for research and focused edits, not a role | Unchanged: not a role agent, out of stage one |
| Model B itself | `.pi/` rendered here by `modelb-axi agents`; `migrate` is not run on Model B | Pi definitions in Model B's own tree | Removed by `modelb-axi agents`, as in any project; `dispatch` runs here by override O7 |

**Kept:** ruling 3 of the dispatcher note (one dispatch path); ruling 5 (Tracks through the dispatcher only after
stage one's measurements: a multi-track project's Mainline still starts its Tracks as today); the contract (the
launcher writes the session, the agent's client files its runs); CR-MDB-146's ruling (no routing, no dispatch).
**Overrides:** none.
**In scope:** the dispatching text of the skills; the procedure's Crucible section; the renders stop and remove.
**Out of scope:** Tracks through the dispatcher; `general-purpose` and the harness's own research sub-agents.
**Points:** 5.

**The choice as it was put (Sandesh #3559), ruled as above:**

- **G1, a project without a routing configuration.** Once the Pi definitions are gone and the dispatcher refuses to
  start without routing, such a project cannot start a role agent at all. (a, recommended) `agents` and `migrate`
  remove the role definitions only from a project that has a routing configuration; for one that has none they keep
  them, say so, and name `modelb-axi routing`. The old path lasts only until the project's routing is written. (b)
  They remove them everywhere, and a project without routing is stopped until its user writes one: one path at once,
  at the cost of a stop.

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
