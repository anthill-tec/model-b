# CR-MDB-148 — Providers as configuration: a second vendor's program, and Pi with a local model

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-20 at the SCRUM, restructuring plan step 13). The
gap analysis writes the spec when this change request is taken up.
**Goal:** 6 (the harness that suits the project)
**Type:** feat (dispatcher providers)
**Points:** 8, the plan's estimate; sized again at the gap analysis.
**Depends on:** CR-MDB-147 (board-authoritative: read `queue`)
**Labels:** dispatcher, providers

## The need

- **Who has it:** the user, who wants a role on another vendor's model or a local one, for capability, price or the
  quota of another plan.
- **What happens today:** after CR-MDB-147 the dispatcher drives one provider. A second needs code.
- **Evidence:** goal 6 and its five reasons; `docs/research/DN-dispatcher-and-routing.md` § Routing 6–7 (local
  models through Pi; a provider is a definition the dispatcher reads); the trials, where Codex built a change and
  reviewed another read-only from a brief.

## For the gap analysis

- A provider definition says how its program is started and how its tokens and quota are measured.
- Not yet measured (the note's list): the Antigravity program, Pi with a local model, any provider's usage interface.
- Rule of building 8 with two providers: VERIFY and AUDIT on the other provider's model.
