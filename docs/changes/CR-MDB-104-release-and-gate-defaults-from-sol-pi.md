# CR-MDB-104 — Release and gate defaults from SoL-Pi 0.1.0's release

**Status:** COMPLETED (plan 276, cycles 367–371; VERIFY 370 PASS with F1–F5, all fixed by the user's ruling in FIX
cycle 371, with F6 — the relocation guard counting an editable install's own path — found by the pre-merge gate's
editable-install run and fixed there; editable-install run 4956 tests, 0 failed, 1 skip; pre-merge gate 4956 tests,
12,410 results, 0 failed, 1 pending; empty `HOME` 4956 tests, 12 skips, the home left empty; clean runner 4895 tests,
0 failed, 26 skips; coverage 6602/7142, 92.4%, no drop; merge approved by the user 2026-12-08). Filed 2026-11-11 as a seed by the user's ruling, from the generator notes in SoL-Pi #1599.
Widened 2026-11-11 by the user (SoL-Pi #1602, PRD D10's 2026-11-11 ruling): item 5 was added and the CR re-scored
5 → 8. Specified 2026-12-08 from the gap analysis, with the user's rulings 1 and 2. Pre-review: ran — 8 points; it
touches a contract (`contracts/crucible-envelope.md`) and another project's surface (the release workflow and
`crucible.toml` other projects are rendered, which SoL-Pi's tests read); the gap analysis needed the user's rulings.
The pre-review's P1–P14 are folded (2026-12-08).
**Type:** defect (four defaults that failed a governed project's release)
**Priority:** P1 — release 1.0.0, wave 2 (user 2026-11-11; board-authoritative: read `queue`).
**Points:** 8 (re-scored at gap analysis: unchanged).
**Depends on:** none on the board. CR-MDB-114 (the hermetic release workflow) rewrites the test jobs later and
keeps §S1's install step ahead of the tests.
**Labels:** release-workflow, gate, release-check, scaffold
**Design reference:** CR-MDB-068/070 (the release workflow rendered from `workflows-src/`); CR-MDB-071 §S5
(`release-check` reads GitHub through the origin remote); CR-MDB-117 (the scaffolded `crucible.toml`); PRD D10's
2026-11-11 ruling (the npm setup order); PRD D6's 2026-12-06 and 2026-12-08 rulings (tests test features; the
system's own output is asserted exactly) and its 2026-12-07 amendment (target projects hear of a change at the
release that ships it).

## Context

SoL-Pi released 0.1.0 on 2026-11-11 under Model B's generated workflow and gate. Four defaults failed it
(#1599, #1602), and SoL-Pi worked round each by hand:

1. **The rendered `test-python` job installs nothing.** `workflows-src/release/test-python.yml` sets up Python
   3.14 and uv, then runs `python -m unittest discover -s tests -t .`. A project whose suite needs its own package
   and its development dependencies fails. SoL-Pi hand-edited the job (`b5d9a3c`) to
   `python -m pip install -e ".[dev]"`.
2. **`[gate] skip = ["ci"]` leaves no-mistakes' `pr` and `push` steps on.** On a git-flow project the gate would
   open a PR from release to main and push the release branch, which fires the release rehearsal. SoL-Pi runs the
   gate with `--skip push,pr,ci` by the user's ruling. Model B scaffolds `skip = ["ci"]`, and its own
   `crucible.toml`, `AGENTS.md` (§ Workflow Rules, the wave-boundary gate), the `crucible` skill and
   `contracts/crucible-envelope.md` say the same.
3. **`modelb-axi release-check` reports every GitHub item `unknown`** when origin uses an SSH host alias
   (`git@github.com-<alias>:owner/repo.git`). `_github_repository` matches `_GITHUB_ORIGIN` only, and
   `_origin_repository` answers "the origin remote is not on github.com; GitHub not read".
4. **The npm setup order cannot be followed.** The rendered header says `NPM_TOKEN` is for the first publish,
   "then add the npm trusted publisher and delete the token". But npm's trusted publisher must complete its first
   publish within 2 days of being created, so one added right after the first publish lapses. And one created
   since 2026-09-03 allows only `npm stage publish` unless direct publishing is ticked, while the job runs
   `npm publish`. SoL-Pi published with a token, revoked it, and holds the trusted publisher as a pre-release
   step. SoL-Pi 0.1.1 (#1609) was then the first publish through a trusted publisher. It worked with the
   workflow as rendered: the publish step's `NODE_AUTH_TOKEN` was empty, the secret having been deleted.

### Measured at gap analysis (2026-12-08)

- **no-mistakes v1.106.1's pipeline steps** are `intent`, `rebase`, `review`, `test`, `document`, `lint`, `push`,
  `pr` and `ci` (the binary's own list of valid steps). `babysit` is not a step: it is the CI monitor's setting,
  which acts only on an open PR, so it is inert when `pr` is skipped. `--skip` takes a comma-separated list.
  Crucible 0.5.0's client requires `[gate] skip` to be a list of non-empty strings without commas, and
  `gate-run` forwards it as `--skip push,pr,ci`; an explicit `--skip` replaces it, and `--skip ""` skips nothing.
- **The development extra.** SoL-Pi and Crucible each declare `[project.optional-dependencies] dev` and install it
  with `pip install -e ".[dev]"`. Sandesh declares only `mcp`. Model B declares none, and an editable install of
  Model B into a fresh Python 3.14 environment works: only `modelb_axi/_assets/` lands in site-packages, with a
  `.pth` pointing at the repository. A `pyproject.toml` holding only tool settings (no `[project]`) makes
  `pip install -e .` fail on a project setuptools cannot discover, where today's job installs nothing and passes.
- **An SSH host alias.** `ssh -G github.com-antojk` prints `hostname github.com`. For an alias the configuration
  does not know, `ssh -G` exits 0 and echoes the alias itself as `hostname`. With stdin closed it may also
  print "Pseudo-terminal will not be allocated…" on stderr. `ssh -G` evaluates `Match exec` in the user's ssh
  configuration, so reading it can run the commands that configuration names.
- **npm 12.2.3** exits 1 for an unpublished package, with `npm error code E404` on stderr (older npm prints
  `npm ERR! code E404`). An error writes a debug log under `~/.npm/_logs/`. E404 also covers a private package
  the caller cannot read; the rendered publish is `--access public`.
- **The npm registry** answers 404 for an unpublished package (`@anthill-tec/modelb-pi`, Model B's own npm
  package, is unpublished) and the versions for a published one (`@anthill-tec/sol-pi`, 0.1.1).
- **What reads the old texts.** The 35 test modules in `/tmp/mdb104/modules.txt` read the rendered workflow,
  `release-check`, the scaffold's `crucible.toml`, the gate rule, the contract or the procedure. Baseline:
  1742 tests, 3673 results, 0 failed. These checks pin the old text:
  §S5 names them.

### The user's rulings (2026-12-08, at gap analysis)

1. **The `test-python` job decides at run time.** The rendered step reads `pyproject.toml` when the job runs.
   The render does not depend on the project's `pyproject.toml`, so `release-check`'s "equals the render"
   comparison is unchanged. It installs with pip, as Crucible and SoL-Pi do.
2. **`release-check` learns whether the npm package is published through `npm view`**, run through the `npm` on
   `PATH` like `gh`. Its tests use a stub `npm`, as they use a stub `gh`.

## Specification

### §S1 — `test-python` installs the project before its tests

1. **The step.** `workflows-src/release/test-python.yml` gains a step named "Install the project", after
   `setup-uv` and before "Run the tests". When the job runs:
   - with a `pyproject.toml` whose `[project]` table declares a `dev` extra (`[project.optional-dependencies]
     dev`), it runs `python -m pip install -e ".[dev]"`;
   - with a `[project]` table and no `dev` extra, it runs `python -m pip install -e .`;
   - with no `pyproject.toml`, or one with no `[project]` table (tool settings only), it installs nothing and
     succeeds, as today.

   The decision reads `pyproject.toml` in the job's working directory, the repository root, with `tomllib`,
   never at render time. A `pyproject.toml` that does not parse fails the step, before any pip call. A project
   whose package lives in a subdirectory (`pypi:<dir>`) with no root `pyproject.toml` installs nothing, as
   today. The script holds no `@@` (the render's placeholder mark), is a `run: |` block, and puts no `build` or
   `hatchling` on a line holding `install`.
2. **The suite line is unchanged:** `python -m unittest discover -s tests -t .`.
3. **Model B's own `.github/workflows/release.yml`** is rendered again from the changed part. It is tracked and
   never hand-edited: GREEN renders it in a sandbox and copies the result, and never runs `modelb-axi
   release-workflow` on the repository. Its job then installs `-e .`, which builds in isolation and leaves no
   build frontend or backend in the runner (CR-MDB-069 §S2's intent holds). The pre-merge gate adds one
   sandboxed client run of the suite with Model B installed `-e .` in a scratch environment (`--python`), since
   CI's first run after the merge is otherwise the first run of that kind.

### §S2 — The gate skips `push`, `pr` and `ci`

1. **The scaffold.** The `crucible.toml` that `init` writes declares `[gate] skip = ["push", "pr", "ci"]`. Its
   comment says why:
   - `push` would push the branch the gate runs on (a release branch's push fires the release rehearsal);
   - `pr` would open a pull request, which a git-flow project merging directly never has;
   - `ci` watches that pull request's checks, so the gate would block until `ci_timeout`.

   The list has no commas inside an entry, as the client requires.

   The comment keeps the sentences on `--skip` replacing the list and `--skip ""` skipping nothing.
2. **Model B's own `crucible.toml`** declares the same list with the same reasons.
3. **The texts that say `["ci"]`** say the three steps and why:
   - `AGENTS.md` § Workflow Rules, the wave-boundary gate;
   - `skills-src/crucible/SKILL.md`, the `[gate] skip` paragraph;
   - `contracts/crucible-envelope.md`, the `gate-run` entry;
   - `docs/research/DN-multi-harness-deploy-model.md`, the line describing the scaffolded `crucible.toml`.

### §S3 — `release-check` resolves an SSH host alias

1. **The forms.** The origin URL parser takes:
   - `https://github.com/<owner>/<repo>`;
   - the scp-like `[<user>@]<host>:<owner>/<repo>` (an alias setup often leaves the user to `~/.ssh/config`);
   - `ssh://[<user>@]<host>[:<port>]/<owner>/<repo>`.

   Each may end in `.git` or `/`. An https URL on any other host is not on GitHub, as today. A host is
   `[A-Za-z0-9._-]+` and never starts with `-`; any other host is not parsed, so it never reaches `ssh` as an
   option.
2. **The host.** When an SSH form's host is `github.com`, the URL is GitHub's, as today. Otherwise
   `release-check` runs `ssh -G -- <host>` with the subprocess timeout, its stdin closed, and reads the
   `hostname` line from stdout only. When that is `github.com`, compared case-insensitively, the URL is
   GitHub's and the repository is `(<owner>, <repo>)`. Every SSH host other than `github.com` goes through
   `ssh -G`, a well-known one (`gitlab.com`) included; no host list is kept.
3. **When it cannot,** the GitHub items stay `unknown`, with a reason naming the host:
   - `ssh` is not on `PATH`;
   - `ssh -G` fails or times out, or prints no `hostname`;
   - the resolved host is not `github.com`. The reason names the host and what it resolved to.
4. **Nothing else changes:** `gh` reads the repository exactly as for a plain GitHub origin. `release-check`
   still writes nothing to the project; `ssh -G` reads the user's ssh configuration, which can run a
   `Match exec` command it names.

### §S4 — The npm setup order

1. **The order** (PRD D10, ruled 2026-11-11):
   1. `NPM_TOKEN` as a repository secret, for the very first publish only;
   2. after it, revoke the token and delete the secret;
   3. add the trusted publisher (this repository, `release.yml`, environment `npm`) within the two days before
      the next release's publish, with "publish directly with `npm publish`" ticked. The job stays `npm publish`;
   4. finally, npm's "require two-factor authentication and disallow tokens".
2. **The texts that give it:**
   - the rendered header, `workflows-src/release/setup-npm.yml`;
   - `init`'s npm next step (`_RELEASE_TARGET_TASKS["npm"]` in `modelb_axi/scaffold.py`);
   - `git-workflow`'s release-target table (its `npm` row) and § Pi package releases;
   - Model B's own procedure, `docs/research/release-automation-crucible-procedure.md` § npm. This replaces
     "after it succeeds: add the trusted publisher". Its § Setup status item for Model B's own first npm
     publish follows the same order. The dated "What Model B adopted" history is left as it is.

   Model B's own `release.yml` header is rendered again with §S1.3's. The texts that say what `release-check`
   reads gain `ssh` (for a host alias) and `npm` (whether the package is published):
   - the `release-check` parser's description in `modelb_axi/cli.py`;
   - `git-workflow`'s "Read release readiness with `modelb-axi release-check`";
   - `docs/install-guide.md`'s `release-check` paragraph.

   These texts are reviewed, not tested.
3. **`release-check`'s npm items.** For the `npm` target, `release-check` reads the package's name from
   `<directory>/package.json`, where the directory is the target's (`npm:<dir>` in `RELEASE_TARGETS`, `.` when
   none is given). It then runs `npm view <name> version` in that directory (so a project `.npmrc` applies),
   through the `npm` on `PATH`, with the subprocess timeout and stdin closed. The call runs whether or not the
   origin is on GitHub: publication does not depend on the repository.
   - **The npm state:**
     - *not yet published*: a nonzero exit with `code E404` on stderr;
     - *published*: exit 0 with a version on stdout;
     - *cannot tell*: anything else — `npm` not on `PATH`, another failure (offline, `ENOTFOUND`), a timeout,
       exit 0 with nothing printed, or `package.json` missing or without a `name`.
   - **Secret `NPM_TOKEN`.** When the secrets list cannot be read (no repository, `gh` absent or failing), the
     item is `unknown` with that reason, as today, whatever the npm state; its detail adds the npm state.
     Otherwise:
     - *not yet published*: `ready` when it is a repository secret; when it is not, `missing`, saying the first
       publish needs it. A `missing` item makes the verb exit 1, which PRD D10 asks for: the first publish
       cannot run without it;
     - *published*: `ready` when it is not a repository secret, saying the trusted publisher publishes; when it
       is one, `ready` with a note to revoke the token and delete the secret;
     - *cannot tell*: today's item (`ready` when present; `unknown`, first publish only, when absent), naming
       why the registry was not read.
   - **npm trusted publisher:** `unknown` in every state (it is never read), naming the fields to check. Its
     detail names, in every state, the two-day window before the release's publish, the direct-publish tick
     and the two-factor end state. When the package is not yet published it adds that npm takes a trusted
     publisher only for a published package, so it comes after the first publish; when the state cannot be
     told, it names why.
   - `CARGO_REGISTRY_TOKEN` and the other targets are unchanged. A present `NPM_TOKEN` is `ready` whether or
     not it has expired; `release-check` cannot read a token's expiry.

### §S5 — Tests

1. **Behaviour** (AC1, AC3, AC4):
   - **§S1.1's step.** The test takes the "Install the project" step's `run` lines from the render (through the
     workflow readers in `tests/_helpers.py`) and runs them with `bash -eo pipefail`, GitHub's default `run`
     shell, in a temporary sample project. A stub `pip` package (`pip/__main__.py` logging its arguments)
     sits first on `PYTHONPATH`, so `python -m pip` resolves to it: nothing is installed and nothing reaches
     the network. Five samples: a `dev` extra, a `[project]` with no `dev` extra, a `pyproject.toml` with no
     `[project]`, no `pyproject.toml`, and a `pyproject.toml` that does not parse (a nonzero exit and no pip
     call). Each case asserts the logged arguments, or that nothing was logged. The test starts processes,
     so its run records its honest tier.
   - **§S3,** in `test_release_check`'s sandbox, whose `PATH` is one sandbox `bin`. A stub `ssh` goes in with
     `write_executable` as the stub `gh` does, and is absent by default, so every existing test keeps its
     results. Cases: an alias resolving to `github.com` (either case), one resolving elsewhere, the
     scp-like form with no user, an `ssh` that fails, no `ssh`, and a host starting with `-` (never run).
   - **§S4.3,** with a stub `npm` the same way: not found, published, failing, empty output and absent, each
     with `NPM_TOKEN` present and absent, and with the secrets list unreadable.
   - **The subprocess allow-list** (`test_only_git_remote_gh_api_get_and_the_stamp_script_read_are_run`)
     admits `ssh -G -- <host>` once for an alias and `npm view <name> version` once.
2. **Data checks of the system's own output are asserted exactly** (PRD D6, 2026-12-08), with the new values:
   - the rendered `test-python` job's steps
     (`…test_python_sets_up_python_3_14_and_uv_then_runs_unittest_discovery`: five steps, the install step
     fourth);
   - the scaffolded `[gate] skip` (`ScaffoldCrucibleTomlTest`'s data assertion);
   - `release-check`'s items;
   - Model B's files against the render (`test_model_b_release_files`).

   The checks over Model B's own tracked files — `ModelBCrucibleTomlTest` and `test_ci_workflow`'s `CHECKS`
   (`STEP_ORDER`, `CONFORMING_CI`, the "four steps" docstring) — are guards over repository artefacts. They are
   updated in place, the smallest change, and the prune chore decides their fate. The `test-python` samples in
   `test_rendered_release_workflow` (`SAMPLE_FULL` and its siblings) and `test_release_rehearsal` take the new
   step. `step_order_faults` joins a run step's lines with " / ", so a `STEP_ORDER` entry is the whole joined
   script.
3. **Prose pins on the changed texts are removed, not rewritten** (PRD D6, 2026-12-06), each with a
   `# MIGRATED at CR-MDB-104` note:
   - `test_rendered_release_workflow`: `npm_token_faults`, `NO_NPM_TOKEN`, `NOT_A_REPOSITORY_SECRET`,
     `AN_ENVIRONMENT_SECRET`, `SAMPLE_NPM_TASK`, the npm part of
     `SetupWordingCheckerProofTest.test_the_sample_task_and_header_pass`,
     `test_npm_token_faults_bite_on_todays_wording`, `test_npm_token_faults_bite_once_per_defect`,
     `NpmSetupTaskTest.test_the_npm_setup_task_meets_f6` and
     `RenderedHeaderSetupTest.test_the_npm_setup_item_calls_npm_token_a_repository_secret_in_order`. The new
     order would fail the shared detector's order check, so its npm use goes. `first_publish_token_faults`,
     `NO_ORDER`, `CARGO_SECRET_NAME`, `CratesSetupTaskTest` and the crates header check stay, their text
     unchanged;
   - `test_init_release_workflow`: `TARGET_NEEDS["npm"]` and its `TARGET_TOKENS` loop;
   - `test_install_guide`: the pins on `git-workflow`'s npm text — `PI_PACKAGE_RELEASE_STEPS`' "npm publish"
     unit, read by `test_git_workflow_releases_names_the_pi_package_publish_and_isolated_install` and its
     proofs, and the `TARGETS_TABLE` npm-row phrases;
   - `test_crucible_project_config`: the `gate_comment_findings` call inside
     `ScaffoldCrucibleTomlTest.test_every_shape_writes_one_root_crucible_toml_declaring_the_gate_skip` (its data
     assertion stays), `gate_comment_findings` and `test_the_comment_detector_both_ways`;
   - `test_client_verb_sweep`: `test_s4b_skip_rationale_is_stated_with_the_gate_verb` and
     `test_s4b_gate_declaration_detectors_both_ways`. These would still pass on §S2's texts; they go by D6's
     rule, not because the change breaks them. `test_s4b_gate_run_is_shown_without_skip_on_every_gate_surface`
     and `test_s4b_no_gate_surface_says_the_gate_needs_skip` stay.
4. **No new test module** unless `AGENTS.md`'s module count changes with it. Helpers go in `tests/_helpers.py`.

## Acceptance criteria

- **AC1 (§S1):** the rendered `test-python` job installs the project as §S1.1 says, proved by running its script
  against the five sample projects. Model B's `release.yml` equals a fresh render, and the suite passes with
  Model B installed `-e .` (the pre-merge gate's extra run).
- **AC2 (§S2):** `init` writes `skip = ["push", "pr", "ci"]`, and Model B's `crucible.toml` declares the same.
  The comments and §S2.3's texts give the reasons (reviewed, not tested).
- **AC3 (§S3):** `release-check` reads GitHub for an origin on an SSH alias that resolves to `github.com`, and
  otherwise reports `unknown` with the host named. A host starting with `-` never reaches `ssh`.
- **AC4 (§S4.3):** `release-check`'s `NPM_TOKEN` and npm trusted-publisher items follow the npm state and the
  secrets list as §S4.3 says. A not-yet-published package with no `NPM_TOKEN` makes the verb exit 1.
- **AC5 (§S4.1–§S4.2):** every text in §S4.2 gives the order of §S4.1, and the texts on what `release-check`
  reads name `ssh` and `npm` (reviewed, not tested).
- **AC6 (§S5):**
  - The pins of §S5.3 are removed with their notes.
  - The data checks are exact with the new values.
  - `ruff check` and `python3 generator/build.py --check` are clean.
  - The suite is green.

## Non-goals

- **Extras other than `dev`, and dependency groups** (`[dependency-groups]`, PEP 735): a project needing another
  set says so in its own `dev` extra.
- **Installing through uv:** `setup-uv` stays where it is, unused by the new step.
- **Changing the publish step:** it stays `npm publish --provenance --access public` with
  `NODE_AUTH_TOKEN: ${{ secrets.NPM_TOKEN }}`, which is empty once the secret is deleted (SoL-Pi 0.1.1). There is
  no `npm stage publish`.
- **The crates order**, which has no such window.
- **CR-MDB-114's hermetic test steps.**
- **A list of non-GitHub hosts** that skip `ssh -G`.
- **Telling SoL-Pi at merge.** By PRD D6's 2026-12-07 amendment, SoL-Pi hears of this CR in release 1.0.0's notice.
  The notice is scoped, since SoL-Pi's `test-python` job carries other hand edits (CR-SLP-007's `setup-bun`,
  `bun install --frozen-lockfile`, `setup-node` and the suite step's `PI_BIN`) that a re-render would lose:
  - its `b5d9a3c` install step ("Install the project with its dev extra") is replaced by the rendered
    "Install the project";
  - its `crucible.toml`'s `[gate] skip` moves to the three steps;
  - the npm header wording changes, which its `tests/release-workflow.test.ts` reads;
  - its other hand edits stay.
