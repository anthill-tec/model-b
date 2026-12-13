# CR-MDB-132 — Claude Code: worktrees, the Sandesh wake and the orchestration skills

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-13 by the user's ruling: DN-multi-harness-deploy-model
§D31, DN-four-harnesses §7.1 R1–R13). Gap analysis and the spec happen in order when this CR starts, beginning with the
live probes DN-four-harnesses §9 lists for this harness.
**Type:** feature (harness support)
**Priority:** P1 — release 1.1.0, after CR-MDB-128 (board-authoritative: read `queue`).
**Depends on:** CR-MDB-131.
**Labels:** harness, multi-harness
**Points:** 13 (DN-four-harnesses §8's estimate; the gap analysis re-measures it).
**Design reference:** DN-four-harnesses (§3 capability matrix, §5 design, §7.1 rulings, §8 split, §9 probes);
DN-multi-harness-deploy-model §D17, §D18, §D31; CR-MDB-128.

## Scope (seed)

1. Worktree entry on Claude Code follows Model B's `.worktrees/<cr>` model (R5).
2. An `asyncRewake` hook runs `sandesh notify` for a real wake (R7).
3. The bootstrap, shutdown and orchestration references are phrased harness-neutrally (R4).
