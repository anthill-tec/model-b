# CR-MDB-138 — Every harness: migrate, release-check, the install guide and the parity matrix

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-13 by the user's ruling: DN-multi-harness-deploy-model
§D31, DN-four-harnesses §7.1 R1–R13). Gap analysis and the spec happen in order when this CR starts, beginning with the
live probes DN-four-harnesses §9 lists for this harness.
**Type:** feature (harness support)
**Priority:** P1 — release 1.1.0, after CR-MDB-128 (board-authoritative: read `queue`).
**Depends on:** CR-MDB-132, CR-MDB-135, CR-MDB-137.
**Labels:** harness, multi-harness
**Points:** 8 (DN-four-harnesses §8's estimate; the gap analysis re-measures it).
**Design reference:** DN-four-harnesses (§3 capability matrix, §5 design, §7.1 rulings, §8 split, §9 probes);
DN-multi-harness-deploy-model §D17, §D18, §D31; CR-MDB-128.

## Scope (seed)

1. `migrate` re-renders, and removes, each recorded harness's files; `release-check` reports per harness.
2. The install guide covers each harness; a parity matrix states what each harness carries (R6, R8, R11, R13).
