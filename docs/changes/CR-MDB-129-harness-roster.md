# CR-MDB-129 — The harness roster and its neutral seams: four harnesses recorded per project

**Status:** **VOID** 2026-12-19 (board `state: VOID`): overtaken by the routing configuration (DN-restructuring-plan, user ruling
2026-12-19). It was a seed, never a finished spec (filed 2026-12-13 by the user's ruling: DN-multi-harness-deploy-model
§D31, DN-four-harnesses §7.1 R1–R13). Gap analysis and the spec happen in order when this CR starts, beginning with the
live probes DN-four-harnesses §9 lists for this harness.
**Type:** feature (harness support)
**Priority:** P1 — release 1.1.0, after CR-MDB-128 (board-authoritative: read `queue`).
**Depends on:** CR-MDB-128.
**Labels:** harness, multi-harness
**Points:** 8 (DN-four-harnesses §8's estimate; the gap analysis re-measures it).
**Design reference:** DN-four-harnesses (§3 capability matrix, §5 design, §7.1 rulings, §8 split, §9 probes);
DN-multi-harness-deploy-model §D17, §D18, §D31; CR-MDB-128.

## Scope (seed)

1. `HARNESS_ROSTER` holds Pi, Claude Code, Codex CLI and Antigravity CLI; a project records one or more in `.env` (R10).
2. `requirements` names each capability's provider per harness; `preflight` checks each recorded harness.
3. `hooks-src/schema.md` gains a per-harness mapping table (events, payloads, block semantics), with the missing-event rule (R6).
4. The trust step per harness is printed by `init` and verified by `preflight` and `release-check`; Model B never writes it (R1).
5. The rendered `AGENTS.md` carries a tool glossary per recorded harness (R4); Codex's `project_doc_max_bytes` is set when Codex is recorded (R12).
