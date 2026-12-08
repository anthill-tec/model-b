# CR-MDB-104 — Release and gate defaults from SoL-Pi 0.1.0's release

**Status:** PENDING. Filed 2026-11-11 as a seed by the user's ruling, from the generator notes in SoL-Pi #1599.
Widened 2026-11-11 by the user (SoL-Pi #1602, PRD D10's 2026-11-11 ruling): item 5 was added and the CR re-scored
5 → 8. Specified 2026-12-08 from the gap analysis, with the user's rulings 1 and 2. Pre-review: due — 8 points; it
touches a contract (`contracts/crucible-envelope.md`) and another project's surface (the release workflow and
`crucible.toml` other projects are rendered, which SoL-Pi's tests read); the gap analysis needed the user's rulings.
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

- **no-mistakes v1.106.1's pipeline steps** are `rebase`, `review`, `test`, `document`, `lint`, `push`, `pr`,
  `ci` and `babysit`. `--skip` takes a comma-separated list, and Crucible 0.5.0's `gate-run --skip` forwards it
  verbatim.
- **The development extra.** SoL-Pi and Crucible each declare `[project.optional-dependencies] dev` and install it
  with `pip install -e ".[dev]"`. Sandesh declares only `mcp`. Model B declares none, and an editable install of
  Model B into a fresh Python 3.14 environment works.
- **An SSH host alias.** `ssh -G github.com-antojk` prints `hostname github.com`. For an alias the configuration
  does not know, `ssh -G` echoes the alias itself as `hostname`.
- **The npm registry** answers 404 for an unpublished package (`@anthill-tec/modelb-pi`, Model B's own npm
  package, is unpublished) and the versions for a published one (`@anthill-tec/sol-pi`, 0.1.1).
- **What reads the old texts.** The 35 test modules in `/tmp/mdb104/modules.txt` read the rendered workflow,
  `release-check`, the scaffold's `crucible.toml`, the gate rule, the contract or the procedure. Baseline:
  1742 tests, 3673 results, 0 failed. These checks pin the old text:
  - prose: the npm order detectors in `test_rendered_release_workflow` (`first_publish_token_faults` and the npm
    samples) and `test_init_release_workflow` (`TARGET_TOKENS`, the trusted-publisher pattern);
  - the gate rationale: `test_client_verb_sweep` (`ci_timeout`, "PR-based") and `test_crucible_project_config`
    (the rationale comment);
  - data: `test_crucible_project_config` (`skip = ["ci"]`), the `test-python` step lists in
    `test_ci_workflow`, `test_rendered_release_workflow` and `test_release_rehearsal`, and the `NPM_TOKEN` items in
    `test_release_check`.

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
   - with a `pyproject.toml` declaring a `dev` extra (`[project.optional-dependencies] dev`), it runs
     `python -m pip install -e ".[dev]"`;
   - with a `pyproject.toml` and no `dev` extra, it runs `python -m pip install -e .`;
   - with no `pyproject.toml`, it installs nothing and succeeds.

   The decision reads `pyproject.toml` with `tomllib` in the job, never at render time. A `pyproject.toml` that
   does not parse fails the step.
2. **The suite line is unchanged:** `python -m unittest discover -s tests -t .`.
3. **Model B's own `.github/workflows/release.yml`** is rendered again from the changed part. It is tracked and
   never hand-edited: GREEN renders it in a sandbox and copies the result, and never runs `modelb-axi
   release-workflow` on the repository. Its job then installs `-e .`.

### §S2 — The gate skips `push`, `pr` and `ci`

1. **The scaffold.** The `crucible.toml` that `init` writes declares `[gate] skip = ["push", "pr", "ci"]`. Its
   comment says why:
   - `push` would push the branch the gate runs on (a release branch's push fires the release rehearsal);
   - `pr` would open a pull request, which a git-flow project merging directly never has;
   - `ci` watches that pull request's checks, so the gate would block until `ci_timeout`.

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
   - the scp-like `<user>@<host>:<owner>/<repo>`;
   - `ssh://<user>@<host>[:<port>]/<owner>/<repo>`.

   Each may end in `.git` or `/`. An https URL on any other host is not on GitHub, as today.
2. **The host.** When an SSH form's host is `github.com`, the URL is GitHub's, as today. Otherwise
   `release-check` runs `ssh -G <host>` with the subprocess timeout, its stdin closed, and reads the `hostname`
   line. When that is `github.com`, the URL is GitHub's and the repository is `(<owner>, <repo>)`.
3. **When it cannot,** the GitHub items stay `unknown`, with a reason naming the host:
   - `ssh` is not on `PATH`;
   - `ssh -G` fails or times out;
   - the resolved host is not `github.com`. The reason names the alias and what it resolved to.
4. **Nothing else changes:** `gh` reads the repository exactly as for a plain GitHub origin.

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
     "after it succeeds: add the trusted publisher".

   Model B's own `release.yml` header is rendered again with §S1.3's.
3. **`release-check`'s npm items.** For the `npm` target, `release-check` reads the package's name from
   `<directory>/package.json`, where the directory is the target's (`npm:<dir>` in `RELEASE_TARGETS`, `.` when
   none is given). It then runs `npm view <name> version` through the `npm` on `PATH`, with the subprocess
   timeout and stdin closed.
   - **Not yet published** (npm reports the package not found, `E404`):
     - secret `NPM_TOKEN`: `ready` when it is a repository secret. When it is not, `missing`, with a detail
       saying the first publish needs it.
     - npm trusted publisher: `unknown`, saying npm adds a trusted publisher only to a published package, so it
       comes after the first publish.
   - **Published** (a version is printed):
     - secret `NPM_TOKEN`: `ready` when it is not a repository secret, with a detail saying the trusted
       publisher publishes. When it is one, `ready` with a note to revoke the token and delete the secret.
     - npm trusted publisher: `unknown` (never read), naming the fields to check. The detail also names the
       two-day window before this release's publish, the direct-publish tick, and the two-factor end state.
   - **Cannot tell** (`npm` not on `PATH`, the call fails or times out, `package.json` missing or without a
     `name`, or no repository): both items keep today's behaviour, and each detail names why the registry was
     not read.
   - `CARGO_REGISTRY_TOKEN` and the other targets are unchanged.

### §S5 — Tests

1. **Behaviour** (AC1, AC3, AC4):
   - **§S1.1's step:** its script is run against three sample projects (a `dev` extra, no `dev` extra, no
     `pyproject.toml`), with `python -m pip` stubbed so nothing is installed. Each case is checked for the pip
     arguments it gives, or for no call.
   - **§S3:** a stub `ssh` on `PATH` covers an alias resolving to `github.com`, one resolving elsewhere, an
     `ssh` that fails, and no `ssh`.
   - **§S4.3:** a stub `npm` covers not found, published, failing and absent, each with `NPM_TOKEN` present and
     absent.
2. **Data checks of the system's own output are asserted exactly** (PRD D6, 2026-12-08), with the new values:
   - the rendered `test-python` job's steps;
   - the scaffolded `[gate] skip`;
   - `release-check`'s items.

   Model B's own `crucible.toml` is checked for the same list.
3. **Prose pins on the changed texts are removed, not rewritten** (PRD D6, 2026-12-06), each with a
   `# MIGRATED at CR-MDB-104` note:
   - the npm order detectors and their samples;
   - `init`'s npm task pins;
   - the gate rationale pins (`ci_timeout`, "PR-based") and the `crucible.toml` comment pin.

   The crates detector stays where its text is unchanged. A shared function keeps its crates use and loses
   its npm use.
4. **No new test module** unless `AGENTS.md`'s module count changes with it. Helpers go in `tests/_helpers.py`.

## Acceptance criteria

- **AC1 (§S1):** the rendered `test-python` job installs the project as §S1.1 says, proved by running its script
  against the three sample projects. Model B's `release.yml` equals a fresh render.
- **AC2 (§S2):** `init` writes `skip = ["push", "pr", "ci"]`, and Model B's `crucible.toml` declares the same.
  The comments and §S2.3's texts give the reasons (reviewed, not tested).
- **AC3 (§S3):** `release-check` reads GitHub for an origin on an SSH alias that resolves to `github.com`, and
  otherwise reports `unknown` with the host named.
- **AC4 (§S4.3):** `release-check`'s `NPM_TOKEN` and npm trusted-publisher items follow whether the package is
  published, as §S4.3 says.
- **AC5 (§S4.1–§S4.2):** every text in §S4.2 gives the order of §S4.1 (reviewed, not tested).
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
- **Telling SoL-Pi at merge.** By PRD D6's 2026-12-07 amendment, SoL-Pi hears of this CR in release 1.0.0's notice.
  The notice says to re-render the workflow and `crucible.toml` and drop the hand edits. It also says that
  `tests/release-workflow.test.ts` asserts the header's npm wording, which changes with the re-render.
