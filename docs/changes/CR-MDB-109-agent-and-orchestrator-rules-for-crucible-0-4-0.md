# CR-MDB-109 — Agent and orchestrator rules for Crucible 0.4.0: test tiers, the pyramid, and orchestration

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-11-21 by the user's rulings of 2026-11-20
and 2026-11-21, on Crucible #1619 and #1622; widened 2026-11-30 by the user with Crucible's #1761, and 2026-12-05 with
the rules-bind-as-written rule). Gap analysis and the spec happen in order when this CR starts.
Pre-review: due (13 points, and the user's rulings were needed).
**Type:** feature (the generated agents' and the orchestrator's rules)
**Priority:** P1 — release 1.0.0, wave 2, right after CR-MDB-108 (board-authoritative: read `queue`).
**Depends on:** CR-MDB-108 (the same templates and stack files; its doc-sync lands first).
**Labels:** agents, templates, orchestration, testing
**Design reference:** PRD-model-b-rationalization D5 and D6 (amended 2026-11-20: a refactor of existing tests
runs as a refactor cycle without RED, on the user's grant); DN-multi-harness-deploy-model §D25 (stack- and
tool-oriented, no project names) and §D26; Crucible #1619 (CR-CRU-259..264), #1620 (Model B's mapping), #1621
and #1622.

## Context

Crucible's 0.4.0 test-isolation work produced rules for every project's agents and orchestrators (#1619
B4–B10, C11–C15), shipped as stated in 0.4.0 (#1622). Model B owns the agent templates, the orchestration
references and the stack skills, so the wording is Model B's. The user ruled (2026-11-20) that they go into one
new CR, filed at the release notes.

## Scope (seed)

1. **Test tiers and the pyramid** — the RED, GREEN, FIX and VERIFY templates for every stack, the stack files
   and the stack skills:
   - B4 tiers are declared by directory, in each stack's idiom;
   - B5 unit means no process, no socket (a loopback fake included) and no real wait; everything heavier is
     integration, and a module importing an integration module is integration;
   - B6 tests are self-contained and non-leaky, and never read operator state;
   - B7 the pyramid: unit tests use mocks or in-process fakes; a live test-only board is for feature-level
     integration tests only, one module per feature, stating why no fake can prove it;
   - B8 no tests that test the tests;
   - B9 demoting a live-board test (the fake answers in the server's own shapes; the server half pinned first);
   - B10 bun route tests reach a board in process; a socket only where the test needs one.
2. **Orchestrator rules** — in `orchestration-common` only (user, 2026-11-30, Crucible #1763): no skill an
   orchestrator runs (bootstrap, shutdown or any other) restates or points to them:
   - C11 one sub-agent at a time, never idle beside a background process; "Parallel agents in one tree"
     stays, as the exception the user grants explicitly (user, 2026-11-21; PRD D6);
   - C12 scratch never holds copies of test files inside the repository tree;
   - C13 the refactor cycle without RED, on the user's grant before `plan-file` (PRD D6, 2026-11-20);
   - C14 a census-style placement measures modules alone too;
   - C15 after a harness crash, orphaned services are found by cwd and torn down, then restarted supervised;
     production is never touched.
   - **The lane rules** (user, 2026-11-30, Crucible #1761; PRD D6): one CR in flight per lane (a solo project
     or one track), merged or closed through the board's verbs before the next CR's branch or plan, a wave's
     order never interrupting it, replacing `orchestration-common`'s "an interjecting CR waits until the
     running cycle is closed"; a board HOLD or refusal means stop and tell the user; when a ruling or finding
     breaks the in-flight CR, ask how to finish or close that CR (revise and continue, reduce its scope, abort
     its plan through the board's verb), never start another; offer the user only options the workflow
     defines; never touch the board's backend (no SQL, not even to read): when no verb does what is needed,
     stop and tell the user.
   - **The rules bind as written** (user, 2026-12-05; PRD D6): the workflow's rules, the skills'
     instructions and the user's rulings are followed as written, never overridden, reinterpreted or worked
     around because it seems better, faster or more helpful; where a rule seems not to fit, the orchestrator
     stops and asks the user and follows the rule meanwhile; a broken rule is reported and repaired at once.
3. **The generated definitions are re-rendered** and the guards move with the text.

## User rulings to take at gap analysis

- **B8 and Model B's own suite** (user, 2026-11-20: decided at this CR's gap analysis): whether "no tests that
  test the tests" binds Model B's own structural gates (for example `tests/test_suite_hygiene.py`'s
  duplicate-helper scan, CR-MDB-032 §S3) or only the agents Model B renders for projects.
- **B6 and Model B's own suite** (user, 2026-11-21: decided with B8): whether "a test never reads operator
  state" binds the reads `AGENTS.md` allows Model B's suite (Crucible's installed clients under
  `~/.crucible/clients/`, CR-MDB-032; pi-subagents' installed source under `~/.pi/agent`, CR-MDB-039), each
  skipping when absent, or only the agents Model B renders for projects. The affected tests are listed first.

## Non-goals

- **Hermetic CI runs for adopting projects** (#1619 D, CR-CRU-263): Crucible's own CI only in 0.4.0; a client
  switch in 0.5.0, requested separately for `workflows-src/` (#1621).
- **Client surface wording** is CR-MDB-108's; `--cycle` on every run is CR-MDB-083's.

## To measure at gap analysis

- Every template, stack file and skill line the rules touch, per stack.
- Whether each rule is stack-general (the sub-agent procedure, stated once) or per stack (the stack files).
- The score (13 points, re-scored 2026-11-30 from 8 for #1761's lane rules) and the behaviour units; whether
  it splits.
