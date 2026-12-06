# CR-MDB-119 — Scope probing: a per-stack skill and tool that check a project's path-to-suite map against its real scoped gate

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-06 by the user's ruling on Crucible's #1839 §4,
its scope-probing recommendation sent with Crucible 0.5.0). Gap analysis and the spec happen in order when this CR
starts. Pre-review: due (8 points; it adds a rendered skill and a deployed tool script that drive another
project's client surface, and the user's ruling was needed).
**Type:** feature (a generated per-stack skill, a tool script, `init` and `agents`)
**Priority:** P1 — release 1.0.0, wave 2, after CR-MDB-115 (user 2026-12-06, over the recommended wave 3;
board-authoritative: read `queue`).
**Depends on:** CR-MDB-115 (when a project starts scoping). Off the board: Crucible 0.5.0 installed locally
(`[gate.scope]`, `pre-merge-gate --scope`, `scopeSelection`, `wouldScope`).
**Labels:** gate, scope, skills, generator, scripts, crucible
**Points:** 8 (user, 2026-12-06).
**Design reference:** DN-multi-harness-deploy-model §D26 (amended 2026-12-06); Crucible #1839 §4 (the
recommendation, its rehearsal and its reference `scope-probe.sh`) and §6; CR-MDB-085 (stack skills rendered per
project); CR-MDB-115.

## Context

Crucible 0.5.0 gives every stack's `pre-merge-gate` a `--scope` flag driven by the project's `[gate.scope]` map,
and narrows by the stack's own graph for rust, Maven and go. Scoping pays only when the map is right: too narrow
silently skips tests that matter, too broad saves nothing, and neither shows until someone checks what a scoped
gate runs for a given change. Crucible rehearsed its own map with one narrow throwaway change per probe and found
what a project must know first: cross-stack couplings must be declared, `ignore` beats a suite glob, the map
lives in `crucible.toml`, the most-coupled suite caps the saving, and a probe whose expected answer is a full gate
costs a full gate, since there is no dry run.

## Scope (seed)

1. **The tool** (`scripts/`, deployed with the tool scripts): for each probe in a spec (name, expected suites or
   `FULL:<reason>`, paths), it makes one narrow harmless change, runs the project's own stack client's
   `pre-merge-gate --scope`, compares the envelope's `scopeSelection` with the expectation, restores the tree,
   and writes a MATCH/MISMATCH summary. It knows per stack how to change each file type harmlessly and where a
   probe belongs (a crate, module or package for the graph stacks; a suite's paths for the map-based ones).
2. **The skill,** rendered per project from its stacks (as CR-MDB-085's stack skills are): when to probe (after
   writing or changing the map, after moving tests between tiers, when a module or suite appears), what to probe
   (one probe per suite's own tests, per shared source area, per declared coupling, one ignored-only change and
   one unmapped path), and how to read a MISMATCH.
3. **Its safety rules:** never push a probe; probe between cycles, since an active cycle refuses an unattributed
   run; prefer a scratch board, since every probe files a gate milestone.
4. **The guards and the rendering:** `init` and `agents` render the skill for a project's stacks; the tool ships
   in the wheel.

## To measure at gap analysis

- Crucible's reference `scope-probe.sh` (#1839 §4): which parts Model B keeps, and its throwaway branch per probe
  against Model B's branch and chore rules.
- Which stacks the tool covers in 1.0.0 (Crucible defers eda and arduino); a stdlib python tool versus fish.
- Whether Crucible's selection dry run (a CR candidate on its side) has landed, which would let a probe cost no
  gate run.
- The behaviour units.
