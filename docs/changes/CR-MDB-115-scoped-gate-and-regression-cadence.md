# CR-MDB-115 — Project visibility, develop CI for a public project, fix-forward, and when a project starts scoping

**Status:** PENDING. Filed 2026-11-27 as a seed, by the user's rulings on Crucible's request #1704, corrected by #1706;
rescoped 2026-12-06 on Crucible's #1839 §6 and §8. Specified 2026-12-11 from the gap analysis and the user's rulings
R1–R4. Pre-review: due (it changes the rendered workflow every public project runs, and its gap analysis needed the
user's rulings).
**Type:** feature (the registry, `init`, `migrate`, `release-workflow`, `workflows-src/`, bootstrap and orchestration
rules)
**Priority:** P1 — release 1.0.0, wave 2, after CR-MDB-114 (the board is authoritative: read `queue`).
**Points:** 8. Filed at 13; lowered at gap analysis by ruling R4.
**Depends on:** CR-MDB-114 (merged: the rendered workflow it extends) and CR-MDB-083 (merged: the test-scope ladder).
**Labels:** gate, regression, scaffold, workflows, bootstrap, design

**Design reference:**
- DN-multi-harness-deploy-model §D26, amended 2026-11-27, 2026-12-06 and 2026-12-11.
- PRD-model-b-rationalization D6 (2026-11-27: what a chore is; 2026-12-06: Crucible 0.5.0's rulings).
- Crucible's requests #1704, #1706 and #1839 (§6, §10).
- CR-MDB-067/070 (the release workflow's test jobs carry no `if:`); CR-MDB-082 (`migrate`'s `.env` repairs);
  CR-MDB-113 (what a chore is).

## Context

Crucible 0.5.0's `cr-close` refuses a CR whose only gate was scoped, so every CR's pre-merge gate is a full run that
measures coverage. A private project therefore already runs a full regression with coverage on every merge. What the
2026-11-27 rulings still add is the public project's CI on every develop push, the project's visibility to choose it,
the fix-forward rule for a red develop, and the guidance on when a project starts scoping its phase agents' runs.

## User rulings (2026-12-11)

- **R1 — no every-N count.** The every-N full regression for a private project is dropped, with the question of where
  its count is kept, and the seed's item 3: coverage is already measured only on full runs.
- **R2 — develop in `release.yml`.** A public project's release workflow adds `develop` to its push branches. Every
  other job already carries an `if:` for master, release/hotfix or the release event, so a develop push runs only the
  test jobs. No second workflow.
- **R3 — visibility from a flag, else `gh`, else private.** `--visibility public|private`; without it, the origin's
  visibility through `gh`; when that cannot be read, `private`. Bootstrap compares the recorded value through `gh`, and
  skips the check when `gh` cannot answer.
- **R4 — one CR, 8 points.**

Orchestrator decision (minor, within the seed): `agents` does not render the workflow, so it neither reads nor writes
the key; `release-workflow` takes the flag in its place.

## Scope

### §S1 — The registry key

`project_schema.toml` gains `PROJECT_VISIBILITY` after `RELEASE_TARGETS`:
- `public` or `private`; validate rule `visibility`; file `.env`, scope `root`; source `ask`, flag `--visibility`.
- **Readers:** `modelb-axi init`, `migrate` and `release-workflow` (render the release workflow); the bootstrap skill
  (the visibility check).
- **Its value when the flag is absent** (R3): the origin's visibility read with `gh` (`gh repo view <owner>/<repo>
  --json visibility`, the repository from `origin` as `release-check` reads it); `private` when there is no origin, no
  `gh`, or `gh` fails. An interactive `init` asks with that value as the default; `--yes` takes it.

### §S2 — `init`, `migrate` and `release-workflow`

- **`init`** records the key and renders the release workflow by it.
- **`migrate`** writes the key when `.env` lacks it, settled as §S1 (the flag, else `gh`, else `private`), and never
  changes a recorded value; a differing `--visibility` is refused, as a recorded mode is. Its envelope names the value
  and its source (`flag`, `gh`, `default`).
- **`release-workflow --visibility`** records a new value and re-renders: the way a project changes visibility.
  Without the flag it uses the recorded value, or settles one as `migrate` does when none is recorded.

### §S3 — The rendered workflow by visibility

`workflows.render` takes the visibility. For `public`, `on.push.branches` is `[develop, master, "release/**",
"hotfix/**"]`; for `private` it is unchanged. The header states the difference in one paragraph:
- a public project's develop pushes run the test jobs only;
- every other job is held to its own branch or event by its `if:`.

The test jobs are unchanged (no `if:`, every publish needs them). Model B is public: its own `release.yml` is rendered
with `public`, and `test_model_b_release_files` renders it so.

### §S4 — Bootstrap's visibility check

Bootstrap Step 0.5, beside the Model B version check:
- read `PROJECT_VISIBILITY`; when it is absent, tell the user to run `modelb-axi migrate` and continue;
- compare it with `gh`'s answer for the origin; when `gh` cannot answer, note the check was skipped and continue;
- **on a mismatch, stop** and tell the user to run `modelb-axi release-workflow --visibility <the repository's>` and
  commit the re-rendered workflow. Going public adds the develop test run; going private removes it.

### §S5 — The orchestration rules (prose, reviewed)

1. **The full runs** (orchestration-common): every CR's pre-merge gate is full and measures coverage; the full
   regression also runs at wave close and before a release; a public project's CI runs the tests on every develop push.
2. **Develop red is fixed forward:** a test-only break is a chore (CR-MDB-113), a production break a new CR; nothing
   merges while develop is red. A red develop CI run is read at bootstrap and before each merge.
3. **When a project starts scoping** (#1839 §6, §10): a young project runs full. Scoping is opt-in and decided from
   evidence: the `wouldScope` each full gate states once the project declares `[gate.scope]`, and cycle runs that exceed
   reasonable limits. The orchestrator puts the switch to the user with that evidence; the map grows with the code.
4. **Designing for module boundaries** (cr-authoring's PRD and DN conventions, and gap-analysis): scoping is only as good
   as the boundaries. One stack-independent way to draw them is domain-driven design's strategic layer: bounded
   contexts and a context map, unit tests within a context, integration tests at its edges and contract tests between
   contexts.

The sub-agent procedure's backstop line names the pre-merge gate, the release and CI as the full runs. The generated
definitions are re-rendered if their text moves.

## Non-goals

- **The every-N count** and coverage moves (R1).
- **A second CI workflow** (R2).
- **Scoping Model B's own runs,** and declaring its `[gate.scope]` map: CR-MDB-119 probes a map first.
- **`agents`** reading or writing the key.
- **Branch protection** or required checks on develop.

## Acceptance criteria

- **AC1:** the schema carries §S1's key; the `visibility` rule refuses any other value. Tested on the schema and the
  rule.
- **AC2:** `init` records the flag's value; without the flag it records `gh`'s answer, or `private` with no origin or
  no `gh` (a stub `gh` on `PATH`). Tested on `init`'s output.
- **AC3:** `migrate` writes a missing key as §S2, never changes a recorded one, refuses a differing flag, and names the
  value and its source. Tested.
- **AC4:** `release-workflow --visibility` records the value and re-renders; without it the recorded value is used.
  Tested.
- **AC5:** the render's push branches are §S3's for each visibility, exactly, and the header carries §S3's paragraph
  exactly; no test job gains an `if:` or a `needs`, and every other job keeps its `if:`. Tested on
  `workflows.render`'s output.
- **AC6:** Model B's `release.yml` equals the public render. Tested.
- **AC7:** §S4 and §S5 are in the bootstrap skill, orchestration-common, the sub-agent procedure, cr-authoring and
  gap-analysis (reviewed).

## Cycles

1. **The key, the three verbs and the render (§S1–§S3)** — red-green.
2. **Bootstrap and the rules (§S4, §S5)** — green only: prose, reviewed.
3. **VERIFY.**

## Test scope

These modules, and every module that reads the schema, `workflows-src/` or the rendered workflow:
- `tests.test_project_registry_schema`
- `tests.test_rendered_release_workflow`
- `tests.test_workflow_render`
- `tests.test_init_release_workflow`
- `tests.test_release_workflow_verb`
- `tests.test_migrate`
- `tests.test_model_b_release_files`
- `tests.test_ci_workflow`
- `tests.test_suite_hygiene`
