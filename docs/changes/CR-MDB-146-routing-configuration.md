# CR-MDB-146 — The routing configuration, and its questions at `init`

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-20 at the SCRUM, restructuring plan step 11). The
gap analysis writes the spec when this change request is taken up.
**Goal:** 6 (the harness that suits the project)
**Type:** feat (dispatcher configuration, init)
**Points:** 5, the plan's estimate; sized again at the gap analysis.
**Depends on:** none (board-authoritative: read `queue`)
**Labels:** dispatcher, routing, init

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
