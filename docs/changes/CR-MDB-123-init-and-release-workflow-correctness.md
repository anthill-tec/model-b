# CR-MDB-123 — `init` and the release workflow: a valid Sandesh id, no silent overwrite, the real production branch

**Status:** COMPLETED (plan 294, cycles 448–451; VERIFY 450 FIX_REQUIRED, F1, F2 and S1–S3 fixed by the user's
ruling in FIX cycle 451; editable-install run and pre-merge gate 5963 tests, 16,859 results, 0 failed, 1 skip; empty `HOME` 5953 tests,
18 skips, the home left empty; clean runner 5887 tests, 0 failed, 34 skips; coverage 9875/10643, 92.8%, a 0.06-point
drop approved by the user; merge approved by the user 2026-12-12). Split from CR-MDB-052 §S4 on 2026-12-12 (items 17–20), after CR-MDB-052's pre-review measured
15–16 points against the cap of 13. Gap analysis: CR-MDB-052's (`/tmp/mdb052g/report.md`, folded there). Pre-review:
ran — CR-MDB-052's (P1–P8, folded here with the user's rulings).
**Type:** fix (`modelb_axi` scaffold, workflows and registry; `workflows-src`)
**Priority:** P1 — release 1.0.0, wave 2, after CR-MDB-052 (board-authoritative: read `queue`).
**Depends on:** none.
**Labels:** init, release-workflow, registry
**Points:** 8 (the pre-review's measure of §S4 with its folds, 6–7).
**Design reference:** DN-scaffold-packaging §10 (the user's 2026-10-03 ruling: `init` refuses a collision);
CR-MDB-050 items 1 and 5 (struck here); CR-MDB-082 (`migrate` and its governed-project test); CR-MDB-094 §S1.4
(`.gitignore` append); CR-MDB-115 (`PROJECT_VISIBILITY` in `.env`, rendered into the workflow).

## Context

CR-MDB-052's gap analysis reproduced four `init` and release-workflow defects:
- **Item 17:** an `init` name with a hyphen (`SoL-Pi`) yields a Sandesh project id that Sandesh refuses.
- **Item 18:** `init` into an existing repository replaces its `AGENTS.md` without a word. In an existing repository
  it also commits the scaffold onto the current branch (`main`) and branches `develop` from it. With `--no-commit`
  it moves `HEAD` to an unborn `develop`.
- **Item 19:** the rendered release workflow names `master` wherever the production branch is meant, also in a
  repository whose git-flow production branch is `main`.
- **Item 20:** the rendered `test-bun` job runs `bun test` without the client's 30-second timeout.

## Rulings (user, 2026-12-12)

- **R1 (CR-052 P1–P4):** `init` refuses only the files it would overwrite, for every target, matching
  DN-scaffold-packaging §10. Files `init` deliberately keeps or merges stay as they are. A governed project is
  pointed to `modelb-axi migrate`; any other repository is told to move the files aside, since taking over an
  existing project (CR-MDB-055) is not supported in 1.0.0. CR-MDB-050 item 5 is struck as done here.
- **R2 (P5):** in an existing repository `init` commits nothing and leaves `HEAD` where it is; it reports what it
  wrote and how to commit it on `develop`. A repository `init` creates still gets the scaffold commit and `develop`.
  CR-MDB-050 item 1 is struck as done here.
- **R3 (P7):** the production branch is one more line in the project's `.env`, `PRODUCTION_BRANCH`, written by
  `init` and read by every render. `.env` is not in CI; the rendered workflow, which CI reads, is committed.

## Scope

### §S1 — A valid Sandesh project id (item 17)

- The id rule becomes Sandesh's own: `[A-Za-z][A-Za-z0-9_]*` (`_SANDESH_ID_RE`, `_check_sandesh_id`).
- `init`'s default id is the name with every character outside `[A-Za-z0-9_]` removed. A default that is empty or
  starts with a digit is refused before the first write, naming `--sandesh-project`.
- An explicit `--sandesh-project` is checked by the same rule before the first write.
- The registry schema row for `SANDESH_PROJECT` and the CLI help text state the rule.

### §S2 — No silent overwrite (item 18; R1, R2)

1. **What is refused.** Before its first write, `init` refuses when any file it would overwrite already exists:
   `AGENTS.md`, `.env.local`, an unmarked hook file (`hooks/README.md`, `hooks/instances/*.toml`, and each hook's Pi wiring
   `.pi/extensions/<command>.ts`, judged by the ownership check `hooks.py` uses), and a `.env`
   holding keys other than the ones `init` carries over (`CRUCIBLE_PROJECT_KEY`, `ARDUINO_CRUCIBLE_PROJECT_DIR`,
   `CRUCIBLE_MAVEN_DIR`); in a monorepo, each sub-project's `AGENTS.md` and `.env` likewise. The refusal names every
   such file. (Measured at RED 448: these are the files `init` writes without an ownership check.)
2. **What is kept.** `.gitignore` (appended), `.envrc`, `CHANGELOG.md`, `crucible.toml`, `package.json`, a `.env`
   holding only carried keys (root or sub-project; each keeps them in the `.env` init writes), `.lean-ctx.toml` (an unmarked one is left alone and reported unmanaged), every file
   placed under the ownership rules (policy, agents, skills, release files), and a hook file carrying Model B's
   marker are handled as today.
3. **Where it points.** A governed project (a root `.env` that records `PROJECT_STACKS`, the test `migrate` uses) is
   pointed to `modelb-axi migrate`. Any other repository is told to move the named files aside and run `init` again.
4. **The dry-run** reports the same refusal and exits the same way.
5. **An existing repository (R2).** `init` commits nothing there and never moves `HEAD`. The envelope says so and
   gives the commands that commit the scaffold on a new `develop` branch.

### §S3 — The production branch (item 19; R3)

1. **The value.** `init` writes `PRODUCTION_BRANCH` to the root `.env`: git-flow's `gitflow.branch.master` if set,
   else `main` when a `main` branch exists and `master` does not (the rule the `block-raw-git-flow` hook uses), else
   `master`. `init --dry-run` shows it. The registry schema gains the row.
2. **Every render reads it.** `release.yml`'s push triggers and `create-release`'s ref; the four places in
   `guard.yml`; the workflow header's comments; and the git-flow setup task `init` runs.
3. **`migrate`** adds a missing line, derived by the same rule, and reports it. **`release-check`** reports the value.
   With no line, `release-workflow` and `release-check` render by the value that rule derives, write nothing, and
   warn, pointing to `modelb-axi migrate` to record it.

### §S4 — The bun test timeout (item 20)

`workflows-src/release/test-bun.yml` runs `bun test --timeout 30000`.

## Acceptance criteria

- **AC1 (§S1):** a sandboxed `init --name 'SoL-Pi'` records `SANDESH_PROJECT=SoLPi`; an explicit id with `-` or `.`,
  and a name whose default starts with a digit, are refused before any write. Asserted.
- **AC2 (§S2):** `init` into a repository holding an unmarked `AGENTS.md` refuses, names it, writes nothing, and points
  to `migrate` when the root `.env` records `PROJECT_STACKS` and to moving the file otherwise; the dry-run does the
  same; a kept file (each of §S2.2's) does not trigger it; in an existing repository `init` makes no commit and `HEAD`
  is unmoved; a new repository gets the commit and `develop`. Asserted.
- **AC3 (§S3):** a repository whose git-flow production branch is `main` gets `PRODUCTION_BRANCH=main` and `main` in
  every rendered place, and no `master`; a repository without git-flow gets `master`; `migrate` adds the line to a
  project without it; `release-check` reports it. Asserted.
- **AC4 (§S4):** the rendered `test-bun` job carries `--timeout 30000`. Asserted.

## Test scope

`test_scaffold`, `test_scaffold_changelog`, `test_init_sandesh_address_and_envrc`, `test_init_register`,
`test_declaration_verbs`, `test_project_permission_policy`, `test_project_registry_schema`,
`test_init_release_workflow`, `test_release_workflow_verb`, `test_release_check`, `test_migrate`,
`test_model_b_release_files`, `test_rendered_release_workflow`, `test_workflow_render`, `test_release_rehearsal`,
`test_ci_workflow`, `test_install_guide`, the docs gate, `test_suite_hygiene` and `test_suite_hermeticity`.

## Cycles

1. The Sandesh id and the overwrite refusal (§S1, §S2; AC1, AC2).
2. The production branch and the bun timeout (§S3, §S4; AC3, AC4).
3. VERIFY.
