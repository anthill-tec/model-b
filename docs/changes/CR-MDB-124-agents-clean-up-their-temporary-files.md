# CR-MDB-124 — Every agent cleans up its temporary files

**Status:** COMPLETED (plan 296, cycles 456–458; VERIFY 457 FIX_REQUIRED, F1, N1 and N2 fixed by the user's ruling
in FIX cycle 458; S1 filed as CR-MDB-125; editable-install run and pre-merge gate 6007 tests, 16,974 results, 0 failed,
1 skip; empty `HOME` 5997 tests, 18 skips, the home left empty; clean runner 5931 tests, 0 failed, 34 skips; coverage
9966/10714, 93.0%; merge approved by the user 2026-12-12). Specified 2026-12-12 from the seed filed the same day (the user's ruling; PRD D6, amended
2026-12-12). Pre-review: none — no trigger: a rule placed as CR-MDB-119 §S4 placed one, and a close-out step.
**Type:** feature (a rule in the rendered agent material)
**Priority:** P1 — release 1.0.0, wave 2 (board-authoritative: read `queue`).
**Depends on:** none.
**Labels:** agent-rules, generator, init
**Points:** 5 (the user's ruling at the gap analysis, 2026-12-12; 3 at filing).
**Design reference:** PRD D6 (amended 2026-12-12); CR-MDB-119 §S4 (how the tool-learning rule reached every agent).

## Context

The orchestrator parked scratch in `~/.cache` and left finished CRs' scratch behind. The user ruled that cleaning up
is every agent's job: "If you put temporary generated files in a folder other than /tmp it is your job to ensure it
is cleaned out after its purpose is met", and, for a file a sub-agent leaves for the orchestrator, "it is the
orchestrator's job to clean up the files once it is consumed. Of course this excludes /tmp." The goal is that no
throwaway temporary files are left to bloat the user's filesystem.

## Gap analysis (2026-12-12)

- **Scratch-to-`/tmp` rules exist; a cleanup rule does not.** `orchestration-common.md` § Worktree isolation ("Throwaway/
  scratch/probe files → `/tmp` via `mktemp`, NEVER anywhere in the repository tree"), `sub-agent-procedure.md`
  ("Throwaway / scratch / probe code → `/tmp/…`") and `verify.md.tmpl` ("never let any incidental write … land
  outside `/tmp` or your worktree") say where scratch goes; none says who removes a temporary file, and none reaches
  the `init`-rendered `AGENTS.md`.
- **The largest bloat is the per-agent test reports.** The Crucible client writes each run's reports to
  `test-reports/<agent>/` in the project (gitignored) and empties only that agent's folder at its next run. Every
  sub-agent id is new, so the folders are never reused: Model B's tree held 447 of them, about 754 MB. The board holds
  every ingested run, so a merged CR's folders are throwaway. Only a chore's close-out removes its own folder
  (`orchestration-common.md` § Chores). The user had the 447 removed at this gap analysis.
- **The tools clean up after themselves.** `rust-dead-scan.py` and `worktree-flow.py` use temporary directories
  they remove.

**Rulings (user, 2026-12-12).**
- **R1:** the existing scratch rules are extended with the cleanup duty and the hand-off duty, not joined by a second
  rule; the rule reaches every agent definition and the `init`-rendered `AGENTS.md`, pinned by a test.
- **R2:** the close-out removes the merged CR's agents' `test-reports` folders.
- **R3:** 5 points.

## Scope

### §S1 — The rule

One sentence, identical in every place, replacing each existing scratch bullet's wording where one stands:

> Scratch files go under `/tmp`; a temporary file or folder created anywhere else is removed by whoever created it as
> soon as its purpose is met, and one a sub-agent creates to pass its findings to the orchestrator is removed by the
> orchestrator once it has read it.

The orchestration bullet keeps its repository-tree clause ("never anywhere in the repository tree, ignored
directories included, and never a copy of a test file") beside it.

### §S2 — Where it stands

- the `AGENTS.md` that `init` renders, under `## Workflow rules`, in the tool-learning bullet (a bullet of its own
  would take the largest render past PRD criterion 1's 100 lines; settled at GREEN 456);
- the five generator templates, so all 21 agent definitions; in `verify.md.tmpl` the incidental-write clause becomes
  "no incidental write (scratch, notes) lands in it or anywhere else in the repository" (VERIFY 457 F1);
- Model B's own `AGENTS.md`, § Runtime/Tooling Preferences;
- `orchestration-common.md` § Worktree isolation and `sub-agent-procedure.md`, replacing their scratch bullets; each
  keeps its clause that scratch never goes in the worktree or the repository.

### §S3 — The close-out removes the test reports

`orchestration-common.md` § Close-out gains a step after `cr-close`: the orchestrator removes `test-reports/<agent>/`
for each agent id that ran for the CR (its RED, GREEN, VERIFY, FIX and spec pre-review agents), and each private
`--reports` directory a parallel agent used; the board holds their runs. The orchestrator's own folder stays (its next run empties it). Model B's own `AGENTS.md` close-out summary says
the same.

## Acceptance criteria

- **AC1:** the `init`-rendered `AGENTS.md` and every rendered agent definition carry §S1's sentence exactly once
  (whitespace collapsed). Asserted, as CR-MDB-119's AC7.
- **AC2 (prose, reviewed):** §S1's sentence in Model B's `AGENTS.md`, `orchestration-common.md` and
  `sub-agent-procedure.md`; §S3's close-out step; the old scratch wording gone where §S2 replaces it.

## Test scope

`test_scaffold`, `test_agent_definition_rules`, `test_generator_role_contract`, `test_pi_agent_definitions`,
`test_orchestration_rules_from_crucible`, `test_harness_neutral_skills`, every module that reads the edited
references or templates, the doc-gate modules `AGENTS.md` names, and `test_suite_hygiene`.

## Cycles

1. The rule, its places and the close-out step (§S1–§S3; AC1, AC2).
2. VERIFY.
