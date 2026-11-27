# CR-MDB-115 — A scoped gate and VERIFY per CR, the full regression on a cadence, and project visibility at init

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-11-27 by the user's rulings, on Crucible's
request #1704, corrected by #1706 the same day). Held for Crucible's side (the path-to-suite map and the
scoped gate's envelope), which is not yet specified; the rule is in force only once the user approves it. Gap analysis and
the spec happen in order when this CR starts. Pre-review: due (13 points; it changes the rendered workflow
and the gate every project runs, and the user's rulings were needed).
**Type:** feature (`init`, `agents`, `migrate`, the registry, `workflows-src/`, skills and orchestration rules)
**Priority:** P1 — release 1.0.0, wave 2, after CR-MDB-114 (user 2026-11-27; board-authoritative: read
`queue`).
**Depends on:** CR-MDB-114 (the rendered workflow it extends) and CR-MDB-083 (the test-scope ladder it
amends) on the board; off the board, Crucible's scoped-gate CR, specified and installed.
**Labels:** gate, verify, regression, coverage, scaffold, workflows, crucible
**Design reference:** DN-multi-harness-deploy-model §D26 (amended 2026-11-27); PRD-model-b-rationalization
D6 (2026-11-21: requests read in time order; 2026-11-27: what a chore is); Crucible's requests #1704, #1697
and #1702; CR-MDB-073 (coverage for the package and scripts) and CR-MDB-083.

## Context

A full regression on every CR's pre-merge gate runs far beyond what the CR changed and costs too much time.
The user ruled (2026-11-27, relayed by Crucible) that the gate is scoped per CR and that full regressions
run on a cadence, set by whether the project is public or private.

## Scope (seed)

1. **The scoped gate:** the type check, lint and unit-check always, plus the suites the project's
   path-to-suite map selects from the CR's changed paths; the full gate for a CR touching shared code (core
   modules, shared client modules, test harnesses, dependency manifests and lockfiles, CI, project
   configuration).
2. **VERIFY runs the same scoped set** (user, 2026-11-27), the whole suite only for shared code; CR-MDB-083's
   ladder follows.
3. **The full regression** at wave close, before a release, and on the cadence: CI on every develop push for
   a public project; a local full regression every N scoped merges (N = 3 to start) for a private one. **The
   orchestrator decides when, and keeps the count itself;** the board keeps none (#1706).
4. **Coverage and its baseline check move to the full regressions** (user, 2026-11-27); a scoped gate measures
   none. Model B's own pre-merge gate procedure and `AGENTS.md`'s coverage baseline follow.
5. **Develop red is fixed forward:** a test-only break is a chore (CR-MDB-113), a production break a new CR;
   no merge while develop is red.
6. **Visibility at `init`:** public or private, recorded in the project's registry only, never in
   `crucible.toml` (#1706); `migrate` and `agents` write it for a project that lacks it.
7. **The rendered workflow by visibility** (user, 2026-11-27): a public project's gains a test job on every
   develop push; a private project's keeps its test job on release, hotfix and master pushes only. Model B is
   public, so its own workflow gains the develop-push job.
8. **Bootstrap catches a change of visibility:** it compares the recorded value with the repository and
   stops on a mismatch; going public sets up the develop CI and switches the cadence, going private turns the
   every-N runs back on.
9. **The orchestration and skill text** (the pre-merge gate, VERIFY, wave close, release) and the guards move
   with it; the generated definitions are re-rendered.

## To measure at gap analysis

- Crucible's scoped-gate CR as specified: the path-to-suite map's keys in `crucible.toml` (segmented per
  stack), the `--suites` and full-gate overrides, and the envelope's scoped-or-full and chosen-suites fields.
- Where the orchestrator keeps the count of scoped merges since the last full regression, so it survives a
  session ending (a registry value, a knowledge fact or the board's history).
- How visibility is read from the repository without a network call where none is available, and the
  `--yes` default at `init`.
- Model B's own path-to-suite map, given that most of its tests are structural gates over shared files.
- The score (13 points filed) and the behaviour units; whether it splits.
