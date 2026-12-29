# CR-MDB-146 — The routing configuration, and its questions at `init`

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-20 at the SCRUM, restructuring plan step 11). The
gap analysis writes the spec when this change request is taken up.
**Goal:** 6 (the harness that suits the project)
**Type:** feat (dispatcher configuration, init)
**Points:** 5, the plan's estimate; sized again at the gap analysis.
**Depends on:** none (board-authoritative: read `queue`)
**Labels:** dispatcher, routing, init

## Gap analysis

**Analysed:** 2026-12-29, develop at f1829df. **Goal:** 6 (the harness that suits the project). **Ruled by Mainline - Genesis,
the user's delegate for design: G1(a), G2(a), G3(a) (Sandesh #3546).**

**As ruled.**

- **One private, machine-local configuration per project under `MODELB_HOME`,** shared by all of that project's
  worktrees and isolated from every other project's. Its key is a stable, non-secret project identifier; where a
  project's `PROJECT_TOKEN` is sensitive, it appears in no path, event or error.
- **A missing, ambiguous or invalid mapping refuses the dispatch** and names `modelb-axi routing`.
- **One versioned writer,** shared by `init`, `migrate` and `modelb-axi routing`: atomic updates, a write made on a
  stale version refused, and a minimal change event carrying no credentials.
- **Rule 8 is checked again at each dispatch** against the model that actually built the work, aliases resolved. An
  inequality of models says nothing of their strength: that judgment stays explicit, with the orchestrator.
- The rule that `migrate` is not run on Model B stands.

**To verify:** two projects on one machine never read each other's configuration; two Tracks of one project read the
same one; a missing, ambiguous and invalid configuration each refuse; a stale write is refused; a model alias of the
builder's model is refused for VERIFY and AUDIT.

| Entry point | File and symbol | Today | Intended |
|---|---|---|---|
| The routing configuration | none | Nothing records a role's harness, model, effort or budget; every role agent runs on Pi on the session's model | One entry per role (RED, GREEN, VERIFY, FIX, AUDIT): harness, model, effort, budget; a version; read afresh at each dispatch (G1) |
| `init`'s questions | `modelb_axi/scaffold.py` `run_init`, its `ask` | Asks nothing of routing | Asks the first routing, one role at a time, with a default each |
| `migrate` | `modelb_axi/scaffold.py` `run_migrate` | — | Asks it for a project that has none; never rewrites one present |
| A routing change | none | — | Written by a command that validates it (G3) |
| Per-machine state | `modelb_axi/config.py` (`install.toml` under `MODELB_HOME`, its own TOML writer, atomic writes); the project's gitignored `.env.local` overlay (`scaffold.py` `_SCHEMA_FILES`) | Holds the installation and per-machine values | One of them, or beside them, holds the routing (G1) |
| The dispatcher | CR-MDB-147 | — | Reads the role's entry before it starts an agent; with no configuration, G2 |

**Measured and found:**

- **Model B itself.** The user ruled that `modelb-axi migrate` is not run on Model B, and override O7 lets
  `modelb-axi dispatch` run in Model B's own tree. So Model B's own routing cannot come from `migrate`: the command
  of G3 writes it.
- **Rule of building 8 needs a fact the configuration can check:** that VERIFY and AUDIT name a different model from
  RED, GREEN and FIX. "Then the stronger of the two" and the consultation line ("a weaker model", "the most advanced
  model") need a ranking the configuration does not hold. So the command refuses only a breach of "another model";
  judging strength stays with the orchestrator, which asks the user where the consultation line says (rule of tool
  or description, R6: both).
- **Multi-track:** a Track's worktree is a separate checkout without the main tree's gitignored files, so a file kept
  in the project tree must be found from a worktree too (G1).
- **Versioned rules** (Genesis #3428): the configuration carries a version; every change raises it and is posted as
  an `orchestrator-event` (the dispatcher note's "routing changes").

**Kept:** DN-dispatcher-and-routing § Routing 1–7 (one provider per harness, a provider as a definition, adapting only
through the configuration, the consultation line, rule 8 refused by the router, local models through Pi); decision 13
(per machine, written by the questions at `init`); § Budgets 2 (a role's cap here; the wave's budget at the SCRUM,
not here).
**Overrides:** none.
**In scope:** the configuration's form, its questions at `init` and `migrate`, the command that shows and changes it,
the rule-8 refusal, the version and its event. **Out of scope:** starting an agent (CR-MDB-147); provider definitions
beyond a harness's name (CR-MDB-148); measuring spend and holding a cap (CR-MDB-149); the wave's budget.
**Points:** 5.

**The choices as they were put (Sandesh #3543), ruled as above:**

- **G1, where it lives.** (a, recommended) Under `MODELB_HOME`, one file per project, keyed by the project's
  `PROJECT_TOKEN`: per machine by construction, found from any worktree, untouched by a re-clone, never committed.
  (b) In the project's gitignored `.env.local`: beside the other per-machine values, but missing in a Track's
  worktree unless it is copied there, and flat keys fit five entries of four fields poorly.
- **G2, a project with none.** (a, recommended) The dispatcher refuses to start an agent, naming the command that
  writes the configuration: no silent default, since a default could put VERIFY on its builder's model. (b) The
  dispatcher falls back to the orchestrator's own harness and model, as today's sub-agents do, and warns.
- **G3, how a change is written.** (a, recommended) One command, `modelb-axi routing`, that shows the configuration
  and sets one role's entry, refusing a rule-8 breach, raising the version and posting the event; `init` and
  `migrate` ask through it. (b) The orchestrator edits the file; the dispatcher checks rule 8 at each start.

## The need

- **Who has it:** the user, who holds plans with more than one provider, and every orchestrator that starts a role
  agent.
- **What happens today:** every role agent runs on Pi, on whatever model the session uses. Nothing records which
  harness, model, effort and budget each role should get, so a role cannot be moved to another model or provider, and
  rule of building 8 (an adversarial role on another LLM) is kept by hand.
- **Evidence:** `docs/research/DN-dispatcher-and-routing.md` § Routing (rulings 1–7) and § Budgets 2; decision 13
  of `docs/research/DN-restructuring-plan.md` (the configuration is per machine, written by the questions at
  `init`); the consultation line for routing changes (user ruling 2026-12-19).

## For the gap analysis

- One entry per role: harness, model, effort and budget, read afresh at each dispatch.
- Each harness is tied to one provider; a provider is a definition in configuration, so a new one needs no new code.
- A change that would put VERIFY or AUDIT on the same LLM as the work it checks is refused.
- Where a per-machine file lives, and how a project with none behaves.
