# CR-MDB-115 — The full regression on a cadence, project visibility at init, and when a project starts scoping

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-11-27 by the user's rulings, on Crucible's
request #1704, corrected by #1706 the same day). **Rescoped 2026-12-06 (user, on Crucible's #1839 §6 and §8):**
Crucible 0.5.0's `cr-close` refuses a CR whose only gate run was scoped, so the scoped per-CR gate and VERIFY's
scoped set are withdrawn (scoping moves to the phase agents' own runs, CR-MDB-083); the cadence, coverage at the
full regressions, fix-forward and visibility at `init` stand, and #1839 §6's guidance on when to start scoping
and on designing for module boundaries joins. Gap analysis and the spec happen in order when this CR starts.
Pre-review: due (13 points; it changes the rendered workflow every project runs, and the user's rulings were
needed).
**Type:** feature (`init`, `agents`, `migrate`, the registry, `workflows-src/`, skills and orchestration rules)
**Priority:** P1 — release 1.0.0, wave 2, after CR-MDB-114 (user 2026-11-27; board-authoritative: read
`queue`).
**Depends on:** CR-MDB-114 (the rendered workflow it extends) and CR-MDB-083 (the test-scope ladder it
amends) on the board; off the board, Crucible 0.5.0 installed locally (its `[gate.scope]`, `--scope`,
`scopeSelection` and `wouldScope`).
**Labels:** gate, regression, coverage, scaffold, workflows, crucible, design
**Design reference:** DN-multi-harness-deploy-model §D26 (amended 2026-11-27 and 2026-12-06);
PRD-model-b-rationalization D6 (2026-11-21: requests read in time order; 2026-11-27: what a chore is;
2026-12-06: Crucible 0.5.0's rulings); Crucible's requests #1704, #1697, #1702 and #1839 (§3, §6, §8, §10, and
its `DN-module-boundaries-and-scoped-testing.md`); CR-MDB-073 (coverage for the package and scripts) and
CR-MDB-083.

## Context

A full regression on every CR's pre-merge gate runs far beyond what the CR changed and costs too much time.
The user ruled (2026-11-27, relayed by Crucible) that full regressions run on a cadence, set by whether the
project is public or private. Crucible 0.5.0 then made the pre-merge gate one full step: `cr-close` refuses a
CR whose only gate is scoped ("a scoped gate counts only after a full one"), so the saving comes from the phase
agents' own narrowed runs (CR-MDB-083), not from the gate (user, 2026-12-06).

## Scope (seed)

1. **The pre-merge gate stays full** (user, 2026-12-06): the orchestrator runs it once per CR, attached to the
   CR's last open cycle, as Crucible 0.5.0 requires. The 2026-11-27 scoped per-CR gate is withdrawn, and so is
   VERIFY's scoped set (VERIFY is limited to the feature and its criteria, CR-MDB-083).
2. **The full regression** at wave close, before a release, and on the cadence: CI on every develop push for
   a public project; a local full regression every N merges (N = 3 to start) for a private one. **The
   orchestrator decides when, and keeps the count itself;** the board keeps none (#1706).
3. **Coverage and its baseline check run on the full runs only** (user, 2026-11-27); Model B's own pre-merge
   gate procedure and `AGENTS.md`'s coverage baseline follow.
4. **Develop red is fixed forward:** a test-only break is a chore (CR-MDB-113), a production break a new CR;
   no merge while develop is red.
5. **Visibility at `init`:** public or private, recorded in the project's registry only, never in
   `crucible.toml` (#1706); `migrate` and `agents` write it for a project that lacks it.
6. **The rendered workflow by visibility** (user, 2026-11-27): a public project's gains a test job on every
   develop push; a private project's keeps its test job on release, hotfix and master pushes only. Model B is
   public, so its own workflow gains the develop-push job.
7. **Bootstrap catches a change of visibility:** it compares the recorded value with the repository and
   stops on a mismatch; going public sets up the develop CI and switches the cadence, going private turns the
   every-N runs back on.
8. **When a project starts scoping** (#1839 §6, §10): a young project runs full; scoping is opt-in, decided from
   evidence — the `wouldScope` each full gate states (shadow mode) — once the system under test has grown and
   a cycle's test runs exceed reasonable limits; the declared map grows with the code. The orchestration rules
   say how the orchestrator reads that evidence and puts the switch to the user.
9. **Designing for module boundaries** (#1839 §6): the project-design guidance (`cr-authoring`'s PRD and DN
   conventions, `gap-analysis`) states that scoping is only as good as the boundaries, and offers domain-driven
   design's strategic layer as one stack-independent way to draw them (bounded contexts, a context map, unit
   tests within a context, integration tests at its edges and contract tests between contexts).
10. **The orchestration and skill text** (the pre-merge gate, wave close, release) and the guards move with
   it; the generated definitions are re-rendered.

## To measure at gap analysis

- With every pre-merge gate full (item 1), whether the every-N count for a private project (item 2) still has
  a run to count: put to the user, not decided by the orchestrator.
- Where the orchestrator keeps the count of merges since the last full regression, so it survives a
  session ending (a registry value, a knowledge fact or the board's history).
- How visibility is read from the repository without a network call where none is available, and the
  `--yes` default at `init`.
- What `wouldScope` reports for Model B's own changes, given that most of its tests are structural gates over
  shared files.
- The score (13 points, user 2026-12-06) and the behaviour units; whether it splits.
