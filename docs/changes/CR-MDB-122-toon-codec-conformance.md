# CR-MDB-122 — Model B's TOON codec decodes every shape Crucible's envelopes use

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-11 by the user's ruling on Crucible's #1851).
Gap analysis and the spec happen in order when this CR starts. Pre-review: to be decided at the gap analysis.
**Type:** fix (the shared TOON codec)
**Priority:** P1 — release 1.0.0, wave 2 (orchestrator's placement at filing; the user may move it;
board-authoritative: read `queue`).
**Depends on:** CR-MDB-119 (its envelope fixtures).
**Labels:** toon, axi, crucible
**Points:** 3 (orchestrator's filing estimate; the gap analysis re-measures it).
**Design reference:** CR-MDB-022 (the codec as the spec-conformant port); Crucible #1849–#1851; the TOON
specification and its reference decoder, `@toon-format/toon`.

## Context

CR-MDB-119 found that Model B's codec (`modelb_axi/toon.py`, and `scripts/toon.py` generated from it) cannot decode
Crucible 0.5.0's `pre-merge-gate --scope` envelopes. Crucible checked all five with the reference decoder (#1851): each
decodes cleanly. The gap is Model B's. CR-MDB-119's tool reads the `scopeSelection` block with its own line reader
instead.

The user's ruling (2026-12-11) lifts the standing "the codec is never changed" rule for this CR only.

## Scope (seed)

1. **The codec decodes the shapes the reference decoder accepts in those envelopes:**
   - a quoted key with a length marker, `"test:unit"[1]: tests/unit/**` → `{"test:unit": ["tests/unit/**"]}`;
   - an empty block, `suites:` with nothing nested → `{}`;
   - an inline empty list, `unit: []`.
2. **Conformance fixtures:** CR-MDB-119's five committed envelopes under `tests/fixtures/scope-probe/` decode to
   what the reference decoder yields. The gap analysis records those expected values by running the reference
   decoder once.
3. **The generated `scripts/toon.py` follows its source;** the existing round-trip and conformance tests still pass.
4. **Whether `scripts/scope-probe.py` then reads the envelope through the codec** instead of its own line reader is
   decided at the gap analysis.
