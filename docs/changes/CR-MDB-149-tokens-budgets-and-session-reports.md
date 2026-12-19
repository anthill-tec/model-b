# CR-MDB-149 — Tokens counted, budgets enforced, sessions reported to Crucible

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-20 at the SCRUM, restructuring plan step 14). The
gap analysis writes the spec when this change request is taken up.
**Goal:** 6 (the harness that suits the project)
**Type:** feat (dispatcher telemetry)
**Points:** 8, the plan's estimate; sized again at the gap analysis.
**Depends on:** CR-MDB-148; Crucible 1.1.0's session commands (board-authoritative: read `queue`)
**Labels:** dispatcher, budgets, crucible

## The need

- **Who has it:** the user, who pays per plan and per token, and the orchestrator, who adapts the routing from what
  agents cost.
- **What happens today:** nobody counts an agent's tokens or holds it to a budget, and the board records no session.
- **Evidence:** `docs/research/DN-dispatcher-and-routing.md` § Budgets and telemetry 1–6; Crucible's 1.1.0 wave
  (its change requests 323–329), which carries the session and price commands; the trials, where both programs report
  tokens as structured output in their non-interactive modes.

## For the gap analysis

- Budgets per role (the routing configuration) and per wave (set at the SCRUM); none per change request.
- A session report: provider and model, plan or pay-per-token, tokens by category, any cost the harness reports, the
  role's cap; the exact commands are Crucible's.
- Crucible records and shows; it decides nothing and stops no agent.
- This change request waits for Crucible 1.1.0 to ship.
