# CR-MDB-083 — Phase agents run only their own tests: one test-scope rule for every adopting project

**Status:** COMPLETED (plan 282, cycles 397–399; VERIFY 398 found F1 and N1–N7, all fixed by the user's ruling
in FIX cycle 399, N6 widening the scope to the `crucible-report-rust` bundle; editable-install run and pre-merge gate
5280 tests, 14,186 results, 0 failed, 1 pending; empty `HOME` 5280 tests, 13 skips, the home left empty; clean runner
5216 tests, 0 failed, 28 skips, on its second run after a PyPI download timeout; coverage 7731/8326, 92.9%; merge
approved by the user 2026-12-09). This CR was filed as a seed on 2026-10-28, into release 1.0.0, wave 2, and widened on
2026-12-06 by item 7. It was specified on 2026-12-09 from the gap analysis and the user's rulings R1–R3 below.
Pre-review: ran — the gap analysis needed rulings from the user. It ran 2026-12-09 at develop `9ad4d2c`, verdict
FOLD-FIRST; its findings P1–P4 are folded into §S1–§S3 and AC3/AC5.
**Type:** workflow (the sub-agent procedure, generated agent definitions, stack files, skills, orchestration rules)
**Points:** 3 (re-scored from 5 at gap analysis, R2).
**Depends on:** CR-MDB-108 (merged). The board is authoritative: read `queue`, not this line.
**Labels:** agents, generator, stacks, skills, crucible, test-scope
**Design reference:**
- DN-multi-harness-deploy-model §D26, as amended 2026-12-06 ("Each cycle tests only what it needs").
- PRD-model-b-rationalization D6 (2026-12-06, Crucible #1839 §10).
- PRD D3 (the canonical definition and its procedure).

## Context

Every project that adopts Model B runs its RED, GREEN, FIX and VERIFY agents from the generated definitions. Those
agents run wider test runs than their phase needs, and a wide run is time spent waiting that adds no safety: the
orchestrator's pre-merge gate runs the whole suite with coverage before any merge.

The user's ruling of 2026-12-06 (§D26 amended) settles the scope:
- RED, GREEN and FIX test the specification at hand, never whole tiers.
- VERIFY is limited to the feature's scope and its criteria. This supersedes the 2026-10-28 rule that VERIFY runs
  the whole suite.
- The full regression is the backstop, at the pre-merge gate, the release's gates and CI.

### Measured at gap analysis (develop `e1f340c`, 2026-12-09)

**The shipped texts disagree on a phase agent's scope:**
- The sub-agent procedure says only "do NOT run the full suite".
- GREEN's definition ends on "the affected test target(s)", without defining "affected".
- FIX's definition ends on a "targeted regression on the affected target(s)", although `regression` is a Crucible
  tier name meaning every declared tier.
- VERIFY's definition runs a "Targeted Regression (NO full-suite, NO coverage)" of the "AFFECTED targets".

**Stack files widen it further:**
- **arduino:**
  - `test_command` is the bare `unit` verb (the whole native suite).
  - GREEN and FIX end on the "full native suite".
  - VERIFY's gate is `regression`, and its description says it "Re-runs the full native suite".
  - Yet `arduino-crucible.py unit` and `test` now take `--tests` and `--name`.
- **quarkus:**
  - GREEN ends on a "module regression" (`mvn-crucible.py module`).
  - VERIFY's "Targeted regression = affected module(s) only".
  - Yet `unit --test <Class>` exists.
- **rust:**
  - The stack file scopes a cycle to "only the affected crates".
  - VERIFY's allowed list runs `test` on "the AFFECTED crates".
  - The generated `rust-stack` skill's `references/orchestration.md` says "Per cycle = targeted (only the affected
    crates …)".
  - A whole crate is a whole build unit, which §D26 forbids. `rust-crucible.py test` requires `--crate` and narrows
    with `--test` and `--filter`.

**`bun` and `python`** already use `test --tests`.

**Run attribution is already in place.** Every TDD role registers `--role <ROLE> --cycle <cycleId>` (CR-MDB-109,
CR-MDB-118). The 0.5.0 clients state that an agent registered bound needs no `--cycle` on its runs.

### The user's rulings (2026-12-09, at gap analysis)

- **R1:** Seed item 6 ("every run names its cycle") is cut. The bound registration already delivers it.
- **R2:** 3 points: wording only, one red-green cycle.
- **R3:** Model B's own `.pi/agents` (untracked since `0c58f40`) are refreshed at this CR's merge. The orchestrator
  runs develop's `migrate` on the checkout: a dry run first, with `.pi` backed up under `/tmp`.

## Specification

### §S1 — One test-scope rule, in the sub-agent procedure

`skills-src/model-b/references/sub-agent-procedure.md` gains a `## Test scope` section. It is the one statement of
the rule; §S2–§S4 point to it rather than restate it. It says:

1. **A phase agent's own tests are:**
   - the tests the cycle writes or changes;
   - the tests that exercise or read a file the agent changed, found by searching the test tree for that file's
     path or module name. That includes the tests inside or beside the file: for example, a Rust
     `#[cfg(test)]` module, selected with `--filter 'test(/<module>::/)'`, or a `*.test.ts` file next to its
     source.
2. **Each run selects them with the stack's narrowest selection:**

   | Client | Selection |
   |---|---|
   | python | `test --tests` |
   | bun | `test --tests` or `--name`; an integration-tier script narrows only through the `integration -- <args>` its script accepts |
   | rust | `test --crate` with `--test` or `--filter`; `unit` and `integration` only with `--crate` (without it they run the whole workspace) |
   | maven | `unit --test <Class>`; for an `*IT` class, `integration --system-prop it.test=<Class>IT` |
   | arduino | `unit --tests` or `--name`; `integration` and `e2e` cannot narrow (a client gap) |

   Where a client cannot narrow a run, the stack file names it as a client gap, and the agent runs the narrowest
   selection there is. Crucible owns closing the gap (§D26).

3. **Never wider:**
   - never a whole tier, suite, crate, module or package;
   - never with coverage;
   - a compile, type or lint check over a build unit (`check`, `compile`, `clippy`) is not a test run and stays
     allowed.
4. **Per role:**
   - **RED, GREEN and FIX** run only their own tests. For FIX, that is per finding.
   - **VERIFY, in branch verification,** runs the feature's tests: the tests the branch added or changed and the
     tests of the files the branch changed. It adds only the checks its criteria need, such as a sandboxed
     end-to-end run or the target build. It never runs the whole suite. Its spec pre-review runs nothing.
5. **A suspected break outside an agent's own tests** is reported as a finding or an escalation, never chased with
   a wider run.
6. **The backstop:** the orchestrator's pre-merge gate is the only full run and the only coverage run, with the
   release's gates and CI.

The TDD section's step 6 points to this section.

### §S2 — The templates

`generator/templates/{red,green,fix,verify}.md.tmpl` point to § Test scope wherever they say which tests to run:
- **"affected":** no undefined "affected" is left.
- **FIX:** the "targeted regression" goes from FIX's steps and final checks.
- **VERIFY:**
  - "Targeted Regression (NO full-suite, NO coverage)" and "the AFFECTED targets" become the feature's tests.
  - First Actions step 4 finds the feature's tests from `git diff <base>..HEAD --stat`, not from the prompt.
  - The report's `### Regression:` line becomes `### Tests: PASS/FAIL (N/N green, the feature's tests)`.
  - Its Never list keeps the full-suite and coverage gate as the orchestrator's.
- **RED:** the chore brief's "Run the affected tiers" becomes the chore's own tests.

The pre-review mode's rule that it runs nothing is unchanged.

### §S3 — The stack files and the stack skill

In `generator/stacks/*.toml`, each stack's run commands follow § Test scope:

| Stack | Change |
|---|---|
| arduino | `test_command` is `unit --tests <stem>`. GREEN's and FIX's final gate, and VERIFY's gate and description, run the feature's native tests with `unit --tests`, plus the target build. The file names `integration` and `e2e` as a client gap; FIX re-runs a sim or HIL tier only as that gap's narrowest selection. VERIFY's coverage step (`regression --coverage`, and "coverage" in its report line) goes, and "fully verifiable by the native suite" becomes the feature's native tests. |
| quarkus | GREEN's "module regression before finishing" and VERIFY's "Targeted regression = affected module(s)" and allowed list become `unit --test <Class>`, or `integration --system-prop it.test=<Class>IT` for an `*IT` class. |
| rust | The cycle scope, VERIFY's allowed `test` runs and FIX's "Targeted crates only" select within a crate (`--crate` with `--test`/`--filter`), never the whole crate. The tier guidance's "targeted `unit`/`integration` runs" always carry `--crate` and a narrowing. VERIFY takes its crates from the diff, not the dispatch prompt. `smoke-test`, `workspace-regression` and `pre-merge-gate` stay the orchestrator's. |
| bun, python | Re-checked. No change unless a line contradicts § Test scope. |

The generated stack skills the agents load change to match:
- `generator/skills/rust-stack/references/orchestration.md`: "Per cycle = targeted (only the affected crates …)".
- `generator/skills/java-stack/references/testing-practices.md`:
  - § Focused Testing First's "Run entire suite for regression checks", and the `module` and bare `integration`
    runs under § Test Suite Commands;
  - § Unit Tests' "`unit` or `module` verb".
- `generator/skills/java-stack/references/maven.md` § Before Every Commit: "the client's `module` verb".
- `generator/skills/java-stack/SKILL.md` § Removing a method: its integration tests are run narrowed, as in §S1.

### §S4 — The `crucible` skill and the brief rule

- **`skills-src/crucible/SKILL.md` § Who runs what:**
  - The RED / GREEN / FIX line and the VERIFY line point to § Test scope.
  - VERIFY runs the feature's tests, never the regression.
- **`skills-src/model-b/references/orchestration-common.md`,** after "The orchestrator adds no extra proof steps":
  a brief never widens a phase agent's runs and names no test list, because the agent's definition chooses its
  tests (§D26).
- **Model B's own `AGENTS.md`** Workflow Rules: "VERIFY runs the whole suite" becomes "VERIFY runs the feature's
  tests". The same change makes the old sentence false.

### §S5 — Regenerated definitions; the local refresh

- `python3 generator/build.py build` re-renders `generator/agents/*.md`, and `--check` is clean.
- GREEN never runs `modelb-axi` on the repository.
- Adopting projects take the change with `modelb-axi migrate`.
- Model B's own `.pi/agents` are refreshed at the merge, by the orchestrator (R3).

### §S6 — Tests

- Prose is reviewed, not tested (PRD D6), so this CR adds no test.
- A wording pin the change breaks is removed, not rewritten, with a `# MIGRATED at CR-MDB-083 (§S2)` note. One
  example is `test_verify_spec_pre_review_mode`'s pins on "targeted regression".
- Fixture strings in other modules that merely contain the old words are left alone unless they fail.
- RED is guard-only and may have no failing test.

### §S7 — The cycles

1. **"The test-scope rule (§S1–§S6)"**, red-green.
2. **VERIFY**, which runs the feature's tests under the new rule, plus the full suite once, as Model B's last VERIFY
   under the old practice.

## Acceptance criteria

All are reviewed, not tested (PRD D6), except AC6.

- **AC1:** The sub-agent procedure has one `## Test scope` section stating §S1's items 1–6, and TDD step 6 points
  to it.
- **AC2:**
  - Each of the four templates points to § Test scope where it names a run.
  - No undefined "affected", no "targeted regression" and no "NO full-suite" remain in them.
  - VERIFY's report line is `### Tests:`.
- **AC3:**
  - **arduino:** no stack file's phase-agent text runs a whole native suite.
  - **quarkus:** no phase-agent text runs a whole Maven module.
  - **rust:** no phase-agent text runs a whole crate, and that includes the `rust-stack` orchestration reference.
  - **java-stack:** no text in the skill the quarkus agents load runs a whole module or suite.
  - arduino's `test_command` selects with `--tests`, and no arduino VERIFY step measures coverage.
  - Each stack file names its client gaps.
- **AC4:**
  - The `crucible` skill's Who-runs-what points to § Test scope.
  - `orchestration-common.md` has the brief rule.
  - Model B's `AGENTS.md` no longer says VERIFY runs the whole suite.
- **AC5:** `generator/build.py --check` is clean, and the rendered definitions carry AC2–AC3's text and point to
  § Test scope.
- **AC6:** The suite is green. Every removed pin carries its `# MIGRATED` note.

## Out of scope

- **Run attribution with `--cycle`** (seed item 6, cut by R1).
- **The scoped gate, the regression cadence and visibility at `init`:** CR-MDB-115.
- **Scope probing:** CR-MDB-119.
- **The `crucible-report-*` bundles:** they describe verbs, not roles.
