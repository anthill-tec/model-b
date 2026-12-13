# CR-MDB-115 — Project visibility, develop CI for a public project, fix-forward, and when a project starts scoping

**Status:** COMPLETED (plan 290, cycles 430–434; VERIFY 433 approved; S1 done by the orchestrator in Model B's local
`.env`, S2, S3 and N1–N5 fixed by the user's ruling in FIX cycle 434; editable-install run and pre-merge gate 5787 tests,
16,381 results, 0 failed, 1 pending; empty `HOME` 5777 tests, 18 skips, the home left empty; clean runner 5713 tests, 0
failed, 33 skips; coverage 9270/9961, 93.1%; merge approved by the user 2026-12-11). Filed 2026-11-27 as a seed, by the user's rulings on Crucible's request #1704, corrected by #1706;
rescoped 2026-12-06 on Crucible's #1839 §6 and §8. Specified 2026-12-11 from the gap analysis and the user's rulings
R1–R4. Pre-review: ran (CR-MDB-115-SPEC-REVIEW, FOLD-FIRST, P1–P15, all folded 2026-12-11). It was due because the CR
changes the rendered workflow every public project runs and its gap analysis needed the user's rulings.
**Type:** feature (the registry, `init`, `migrate`, `release-workflow`, `release-check`, `workflows-src/`, bootstrap and
orchestration rules)
**Priority:** P1 — release 1.0.0, wave 2, after CR-MDB-114 (the board is authoritative: read `queue`).
**Points:** 8. Filed at 13; lowered at gap analysis by ruling R4.
**Depends on:** CR-MDB-114 (merged: the rendered workflow it extends) and CR-MDB-083 (merged: the test-scope ladder).
**Labels:** gate, regression, scaffold, workflows, bootstrap, design

**Design reference:**
- DN-multi-harness-deploy-model §D26, amended 2026-11-27, 2026-12-06 and 2026-12-11.
- PRD-model-b-rationalization D6 (2026-11-27: what a chore is; 2026-12-06: Crucible 0.5.0's rulings).
- Crucible's requests #1704, #1706 and #1839 (§6, §10).
- CR-MDB-067/070 (the release workflow's test jobs carry no `if:`); CR-MDB-068 §S7 (Model B's own files equal the
  render); CR-MDB-082 (`migrate`'s `.env` repairs); CR-MDB-104 §S3 (the origin, an SSH host alias resolved);
  CR-MDB-113 (what a chore is).

## Context

Crucible 0.5.0's `cr-close` refuses a CR whose only gate was scoped, so every CR's pre-merge gate is a full run that
measures coverage. A private project therefore already runs a full regression with coverage on every merge. The
2026-11-27 rulings still add four things:
- a public project's CI on every develop push;
- the project's visibility, to choose it;
- the fix-forward rule for a red develop;
- guidance on when a project starts scoping its phase agents' runs.

## User rulings (2026-12-11)

- **R1 — no every-N count.** The every-N full regression for a private project is dropped, with the question of where
  its count is kept, and the seed's item 3: coverage is already measured only on full runs.
- **R2 — develop in `release.yml`.** A public project's release workflow adds `develop` to its push branches. Every
  other job already carries an `if:`, so a develop push runs only the test jobs. No second workflow. Confirmed at
  pre-review:
  - `create-release` is held to master;
  - `rehearse` is held to release/hotfix;
  - each publish job is held to the release event.
- **R3 — visibility from a flag, else `gh`, else private.**
- **R4 — one CR, 8 points.**

Orchestrator decisions (minor, within the rulings):
- `agents` does not render the workflow, so it neither reads nor writes the key.
- `release-workflow` takes the flag.
- Bootstrap stops on a mismatch only when a workflow is rendered (P10).
- Cycle 1 splits in two (P15).

## Scope

### §S1 — The key and how a value is settled

**The schema row.** `project_schema.toml` gains `PROJECT_VISIBILITY` after `RELEASE_TARGETS`:
- **Values:** `public` or `private`; validate rule `visibility`.
- **Placement:** file `.env`, scope `root`.
- **Source:** `ask`, flag `--visibility`, `required = false`.
- **Readers:** `modelb-axi init`, `migrate`, `release-workflow` and `release-check` (render the release workflow); the
  model-b skill (the naming registry); the bootstrap skill (the visibility check).

No new source kind is added.

**Settling a value.** A command that settles a value never reads it from an empty `.env` line. It settles it before
`resolve_registry`, into the `--visibility` dest, so validation always sees a non-empty value. It tries these in order:
1. **`flag`:** `--visibility`.
2. **`gh`:**
   - the repository comes from `_origin_repository` (an SSH host alias resolved);
   - run `gh repo view <owner>/<repo> --json visibility` from the project root;
   - map `PUBLIC` to `public`, and `PRIVATE` or `INTERNAL` to `private`.

   `gh` is not run when there is no GitHub origin.
3. **`default`:** `private`, when there is no origin, no `gh`, a non-zero exit, unparseable output or any other
   answer. When there is a GitHub origin, a warning names the reason (`gh is not on PATH`, or the `gh` command and
   its exit). With no origin, or one not on GitHub, `private` is the normal result, and no warning is given (settled
   at GREEN 431).

`init` prints the settled value with its source on stderr. It has no prompt: every `init` value comes from its flag.

### §S2 — `init`, `migrate`, `release-workflow` and `release-check`

**`init`**
- Settles the value as §S1 does, records it, and renders the release workflow by it.
- A fresh `init` usually has no origin, so it records `private` unless `--visibility public` is passed.

**`migrate`**
- **A missing key** is settled as §S1 does (the flag, then `gh`, then `default`) and written to the root `.env` only,
  after `RELEASE_TARGETS` or appended.
- **A recorded key** is never changed; a differing `--visibility` is refused, as a recorded mode is.
- **Its envelope** carries `visibility: {"value", "source"}`, with source `recorded|flag|gh|default`. A written key
  adds the `registry` entry `{file: ".env", key: "PROJECT_VISIBILITY", action: "added", value}`.
- **`--dry-run`** settles the value, may call `gh` (a read), and writes nothing.
- **It is no longer wholly offline.** `migrate` reads the origin (`git remote get-url origin`, and `ssh -G` for an
  alias) and runs `gh` only when the key is absent and `--visibility` is not given. Otherwise it stays offline.
  `MigrateStaysOfflineTest` is migrated to say so, and Model B's `AGENTS.md` "offline" clause is amended.

**`release-workflow`**
- `--visibility` records a new value and re-renders: this is how a project changes visibility.
- Without the flag it uses the recorded value. When none is recorded, it settles one as §S1 does.
- It records the value whenever it settles one, writing `.env` after the files are placed, as `RELEASE_TARGETS` is.
- Its envelope carries `visibility: {"value", "source"}`, with source `flag|recorded|gh|default`.

**`release-check`**
- Renders with the recorded value, or `private` when none is recorded.
- Never runs `gh` for it.

### §S3 — The rendered workflow by visibility

**The signature:** `workflows.render(stacks, targets, source_dir, *, visibility)`. `visibility` is keyword-only with
no default. Any value other than `public` or `private` raises `ValueError`.

**The push branches,** flow form:
- `private`: `[master, "release/**", "hotfix/**"]` (unchanged);
- `public`: `[develop, master, "release/**", "hotfix/**"]`.

**The header** carries one paragraph, the same in every render. It sits after "Every publish needs the tests." and
before "Recovery:":

```yaml
# A public project's workflow also runs on every develop push. There,
# only the test jobs run: every other job's `if:` holds it to its own
# branch or event.
```

**Unchanged:** the test jobs carry no `if:`, every publish job needs them, and the Setup section gains no task.

**Model B's own workflow.** Model B is public, so its own `release.yml` is the public render. CR-MDB-068 §S7's contract
becomes `render(["python"], ["pypi", "npm:pi-package"], workflows-src, visibility="public")`.
`test_model_b_release_files` writes `MODEL_B_VISIBILITY = "public"` and never reads `.env`.

### §S4 — Bootstrap's visibility check

This sits in bootstrap Step 0.5, beside the Model B version check:
- **Absent key:** when `PROJECT_VISIBILITY` is absent, tell the user to run `modelb-axi migrate`, and continue.
- **The comparison:** at the project root, run
  `gh repo view "$(git remote get-url origin)" --json visibility --jq .visibility`. Map the answer as §S1 does.
  - An origin `gh` cannot resolve (an SSH host alias included), or any failure, means `gh` cannot answer: note that the
    check was skipped, and continue.
- **On a mismatch,** when `RELEASE_TARGETS` is recorded, **stop.** Tell the user to run
  `modelb-axi release-workflow --visibility <the repository's>` and commit the re-rendered workflow. Going public adds
  the develop test run; going private removes it.
  - With no `RELEASE_TARGETS`, nothing is rendered: note the mismatch and continue.

### §S5 — The orchestration rules (prose, reviewed)

1. **The full runs** (orchestration-common):
   - every CR's pre-merge gate is full and measures coverage;
   - the full regression also runs at wave close and before a release;
   - a public project's CI runs the tests on every develop push.
2. **Develop red is fixed forward.** This extends orchestration-common's existing rule ("A red CI after a chore is
   repaired at once"), not a second rule:
   - a test-only break is a chore (CR-MDB-113), a production break a new CR;
   - nothing merges while develop is red;
   - in a public project, the latest develop run is read at bootstrap and before each merge, through gh-axi:
     `gh run list --workflow release.yml --branch develop --limit 1 --json conclusion`.
3. **When a project starts scoping** (#1839 §6, §10). A young project runs full. Scoping is opt-in and decided from
   evidence:
   - the `wouldScope` each full gate states once the project declares `[gate.scope]`;
   - cycle runs that exceed reasonable limits.

   The orchestrator puts the switch to the user with that evidence. The map grows with the code.
4. **Designing for module boundaries** (cr-authoring's PRD and DN conventions, and gap-analysis). Scoping is only as
   good as the boundaries. One stack-independent way to draw them is domain-driven design's strategic layer:
   - bounded contexts and a context map;
   - unit tests within a context;
   - integration tests at its edges;
   - contract tests between contexts.
5. **The model-b skill's registry key list** names `PROJECT_VISIBILITY`.
6. **The install guide:**
   - its `init` example says a fresh project records `private` unless `--visibility public` is passed;
   - its `release-workflow` paragraph names `--visibility`.
7. **Model B's `AGENTS.md`:** the migrate "offline" clause (§S2).

The sub-agent procedure's backstop line already names the gate, the release and CI, so it is unchanged. No generated
definition carries this text.

## Non-goals

- **The every-N count** and coverage moves (R1).
- **A second CI workflow** (R2).
- **Scoping Model B's own runs** and declaring its `[gate.scope]` map: CR-MDB-119 probes a map first.
- **Gate checks that keep module boundaries from eroding** (#1839 §6): guidance only here.
- **`agents`** reading or writing the key.
- **Branch protection,** or required checks on develop.
- **An `init` prompt** (P1).

## Acceptance criteria

- **AC1:** the `visibility` rule accepts `public` and `private` and refuses any other value. `init`'s `.env` carries
  `PROJECT_VISIBILITY` after `RELEASE_TARGETS`. Tested on the rule and on `init`'s output.
- **AC2:** `init` settles the value as §S1 does. Tested with a stub `gh` (`PUBLIC`, `PRIVATE`, `INTERNAL`, a failure),
  with no origin, and with the flag. The `gh` argv is asserted from the stub's log, and the source is printed.
- **AC3:** `migrate`:
  - writes a missing key as §S2 does, with the envelope's `visibility` and `registry` entry;
  - never changes a recorded key, and refuses a differing flag;
  - runs no `gh` and no `git remote` when the key is recorded or the flag is given;
  - writes nothing under `--dry-run`.

  Tested.
- **AC4:** `release-workflow`:
  - `--visibility` records the value and re-renders;
  - without the flag, it uses the recorded value, or settles and records one;
  - its envelope carries `visibility`.

  `release-check` renders with the recorded value, or `private`, and runs no `gh` for it. Tested.
- **AC5:** the render's push branches are §S3's for each visibility, exactly. The header carries §S3's paragraph
  exactly, at its position. `render` refuses another value and has no default. No test job gains an `if:` or a
  `needs`, and every other job keeps its `if:`. Tested on `workflows.render`'s output.
- **AC6:** Model B's `release.yml` equals the public render. Tested.
- **AC7:** §S4 and §S5 are in the bootstrap skill, orchestration-common, the model-b skill, cr-authoring,
  gap-analysis, the install guide and `AGENTS.md` (reviewed). The existing registry-name gates pass on them.

**Every `gh` test** runs in `tests.test_release_check`'s sandbox (lifted into `tests/_helpers.py` if a second module
needs it). That sandbox is a one-directory `PATH` with a `git`/`python3` shim, an argv-logging `gh` stub and an `ssh`
stub, so a real `gh` is unreachable. A fixture with no GitHub origin calls no `gh`, so existing `init` and `migrate`
fixtures stay offline.

## Cycles

1. **The render, `release-workflow`, `release-check` and Model B's own file (§S3, the §S2 parts for those verbs;
   AC4–AC6)** — red-green.
2. **The key, the settle step, `init` and `migrate` (§S1, §S2; AC1–AC3)** — red-green.
3. **Bootstrap and the rules (§S4, §S5; AC7)** — green only: prose, reviewed.
4. **VERIFY.**

Cycle 1 needs a settled value before cycle 2 exists. Until then, `release-workflow` uses the recorded value, or
`private`. Cycle 2 replaces that with §S1's settle step.

## Test scope

These modules, and every module that reads the schema, `workflows-src/` or the rendered workflow:
- `tests.test_project_registry_schema`
- `tests.test_rendered_release_workflow`
- `tests.test_workflow_render`
- `tests.test_init_release_workflow`
- `tests.test_release_workflow_verb`
- `tests.test_release_check`
- `tests.test_release_rehearsal`
- `tests.test_release_targets`
- `tests.test_migrate`
- `tests.test_model_b_release_files`
- `tests.test_ci_workflow`
- `tests.test_project_setup_section`
- `tests.test_bootstrap_shutdown_registry`
- `tests.test_install_guide`
- `tests.test_suite_hygiene`

**Pins that invert (migrated, marked):**
- `test_ci_workflow`'s `CI_BRANCHES`, and its "develop added" mutation, which becomes Model B's conforming file;
- `test_rendered_release_workflow`'s `RELEASE_BRANCHES`;
- `test_project_registry_schema`'s root-`.env` fixture text, `ASK_FLAGS` and `SCHEMA_KEYS`;
- `test_migrate`'s exact `registry` and envelope pins;
- `MigrateStaysOfflineTest`.
