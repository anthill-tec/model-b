# CR-MDB-147 — Dispatch on one provider: start lean, confined, the turn confirmed, role and brief in the first prompt

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-20 at the SCRUM, restructuring plan step 12). The
gap analysis writes the spec when this change request is taken up.
**Goal:** 6 (the harness that suits the project)
**Type:** feat (modelb-axi dispatch)
**Points:** 13, the plan's estimate; sized again at the gap analysis.
**Depends on:** CR-MDB-144, CR-MDB-146 (board-authoritative: read `queue`)
**Labels:** dispatcher

## The need

- **Who has it:** every orchestrator that starts a role agent, and the user, whose accounts and quotas pay for them.
- **What happens today:** role agents start only as Pi sub-agents, inside the orchestrator's own harness. Reaching
  another vendor's models through a third-party plugin got the user's account banned; a vendor's own program, on the
  user's login, is first-party use.
- **Evidence (the trials of 2026-12-19, `docs/research/DN-dispatcher-and-routing.md`):**
  - the same one-word reply cost 193,485 tokens of context with the user's personal settings and tool servers, and
    3,144 with only the project's;
  - a vendor's sandbox did not confine its shell, which ran through a tool server from the user's own configuration;
  - a prompt sent the instant an agent reported ready was lost, though the launcher reported success.

## For the gap analysis

- `modelb-axi dispatch`: one short-lived process per dispatch, never a service; override O7 lets it run in Model B's
  own tree.
- It sets the model and effort, starts the vendor's program lean and confined to the project root (or the change
  request's worktree), uses `herdr` where the machine has it, confirms a turn started, and hands the role and the
  brief in the first prompt.
- Decision 12: in stage one the brief states a rule a hook enforces today, the dispatcher confines the agent, and
  breaches are counted.
- One provider in this change request; more come with CR-MDB-148.
