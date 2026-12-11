# CR-MDB-114 — The rendered release workflow runs each test job hermetically, through Crucible's hermetic runner

**Status:** COMPLETED (plan 289, cycles 425–429; VERIFY 428 approved with S1 and N1–N3, all fixed by the user's
ruling in FIX cycle 429; editable-install run and pre-merge gate 5710 tests, 15,610 results, 0 failed, 1 pending; empty
`HOME` 5700 tests, 18 skips, the home left empty; clean runner 5636 tests, 0 failed, 33 skips; coverage 9160/9846,
93.0%, no drop; merge approved by the user 2026-12-11). Filed 2026-11-27 as a seed, by the user's ruling on Crucible's request #1702, which #1621
promised. Specified 2026-12-11 from the gap analysis and the user's rulings R1–R6. Pre-review: ran
(CR-MDB-114-SPEC-REVIEW, FOLD-FIRST, P1–P11, all folded 2026-12-11). It was due because the CR changes the rendered
workflow other projects run and its gap analysis needed the user's rulings.
**Type:** feature (`workflows-src/`, `modelb_axi/workflows.py`, the rendered release workflow)
**Priority:** P2 — release 1.0.0, wave 2, before CR-MDB-052 (the board is authoritative: read `queue`).
**Points:** 8. Filed at 5; raised at gap analysis by ruling R2 (every stack).
**Depends on:** Crucible 0.5.0, released and installed (`crucible-axi` 0.5.0 is on PyPI; the local install is
0.5.0).
**Labels:** workflows, release, ci, crucible, testing

**Design reference:**
- PRD-model-b-rationalization D6 (2026-11-21: requests read in time order): Crucible's requests #1619 (item D),
  #1621 and #1702.
- CR-MDB-067 and CR-MDB-070: the release workflow and its test jobs, which gate every publish and carry no `if:`.
- CR-MDB-068: the workflow's parts and their rendering; §S7, the suite step sets no environment variable.
- CR-MDB-069 §S2: no step installs a build frontend or backend.
- The installed 0.5.0 surfaces: `crucible-axi install --help` and `_crucible_hermetic.py --help`, the manifest
  `~/.crucible/crucible-clients.json`, and the 0.5.0 release notes.

## Context

Crucible 0.5.0 ships a hermetic runner, `_crucible_hermetic.py`, with `_crucible_tripwire.py`, among its installed
clients. It runs a command in a new unprivileged user and network namespace:
- only `lo` is up and every capability is dropped;
- `HOME` is an empty directory under `--log-dir`;
- the `XDG_*` and operator registry variables are unset, and `DOCKER_HOST` points nowhere;
- the rest of the caller's environment is kept;
- the toolchain stores (`CARGO_HOME`, `RUSTUP_HOME`, `ARDUINO_DIRECTORIES_DATA`, `PLAYWRIGHT_BROWSERS_PATH`) default
  to the original home's.

A tripwire listens on each `--port` and answers 503. The runner exits 99 on any hit, 90–95 on a setup failure, and
otherwise with the command's own code. It needs no board.

The release workflow Model B renders runs each stack's tests directly. A test that reaches an operator's board or the
network passes silently. Crucible asks (#1702) that each test step run through the hermetic runner, as its own CI
does.

**Measured (2026-12-11):**
- **A deliberate trip** through the installed runner: exit 99, and a line
  `HIT <time> port=3849 peer=… pid=… cwd=… cmd=curl …` followed by `| GET /hermetic-trip-probe HTTP/1.1`. `curl`
  itself exits 0 on the 503.
- **Model B's suite under the client's `test --hermetic`:** no tripwire hit, but 16 failures and errors. Every one
  builds or installs Model B's package through `uv`, which fetches the build backend `hatchling` from PyPI, and the
  namespace has no route.
- **The same 12 modules,** with uv's cache warmed outside by `uv build` and then used inside with `UV_OFFLINE=1`:
  1195 results, 0 failed, 3 skipped.
- **Maven** (pre-review, a minimal junit-jupiter 5.11.4 project, surefire 3.5.2, Maven 3.9.9):
  - `dependency:go-offline` and then `-o verify` fails. The surefire JUnit Platform provider is resolved only when the
    tests run.
  - A full online `verify` and then `-o verify` succeeds.
- **The install route** (pre-review): `crucible-axi==0.5.0` resolves from PyPI with no dependencies, and the clients
  land at `<target-dir>/clients/`. A fresh install takes about 11 s and 106 MB. It downloads Bun, then installs
  Crucible's server from npm into the home's `~/.bun`. The bun job, whose Bun is already found, skips the download.

## User rulings (2026-12-11)

- **R1:** the rendered workflow installs `crucible-axi` at a pinned version. A project picks up a newer Crucible when
  Model B renders the workflow again.
- **R2:** all five test parts go hermetic in this CR: python, bun, rust, maven and arduino.
- **R3:** arduino's job splits into an optional project `ci-setup`, run outside the namespace, and `ci-test`, run
  inside it.
- **R4:** agent briefs and the pre-merge gate do not use the client's `--hermetic` in this CR. Revisit once Model B's
  wheel-building tests run offline.
- **R5 (pre-review P1):** maven warms with one full online `verify`, then runs `verify` again offline inside the
  runner, which gives the verdict. The suite runs twice.
- **R6 (pre-review P4):** each test job installs the runner through the documented install, as hosted runners start
  empty. No request goes to Crucible, and no test runs the install: it is asserted on the render only.

Decided at gap analysis by the orchestrator:
- **The install route** is the one `crucible-axi install --help` documents, run through `uv tool run`, so no
  `PATH` setup is needed. Its cost (about 11 s, Bun and Crucible's server) is accepted (R6). It never starts the
  server, so CI stays board-free.
- **The tripwire port** is 3849, the shipped board port. A hosted runner has no other operator board.
- **Every test job carries the deliberate-trip probe,** so each job proves its runner fires before it trusts a clean
  verdict.

## Scope

### §S1 — The hermetic steps every test job carries

After the job's existing setup and every step that needs the network (§S3), each of the five test parts carries these
steps, in this order. `<version>` is §S2's pin.

1. `astral-sh/setup-uv`, pinned like every action, when the part has no such step yet (python already has one).
2. **Install Crucible's hermetic runner:**

   ```yaml
   - name: Install Crucible's hermetic runner
     run: uv tool run --from "crucible-axi==<version>" --python 3.14 crucible-axi install --target-dir "$RUNNER_TEMP/crucible" --no-service
   ```

3. **Allow unprivileged user namespaces** where the kernel restricts them. The runner still refuses, with exit 90–95,
   when the namespace is denied.

   ```yaml
   - name: Allow unprivileged user namespaces (the hermetic runner)
     run: |
       if [ -e /proc/sys/kernel/apparmor_restrict_unprivileged_userns ]; then
         sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0
       fi
   ```

4. **The deliberate trip.** It passes only when the runner exits with the tripwire's code 99 and the log names the
   probe's request:

   ```yaml
   - name: Deliberate trip — a probe to 3849 fails the hermetic runner
     run: |
       set +e
       log="$RUNNER_TEMP/hermetic/trip"
       python3 "$RUNNER_TEMP/crucible/clients/_crucible_hermetic.py" \
         --log-dir "$log" --port 3849 -- \
         curl -sS -o /dev/null http://127.0.0.1:3849/hermetic-trip-probe
       status=$?
       set -e
       if [ "$status" -ne 99 ]; then
         echo "::error::the hermetic runner exited $status, not the tripwire's code 99"
         exit 1
       fi
       if ! grep -q '^HIT .* port=3849 ' "$log/tripwire.log" \
           || ! grep -q '| GET /hermetic-trip-probe ' "$log/tripwire.log"; then
         echo "::error::the tripwire log names no port=3849 hit of the probe"
         exit 1
       fi
   ```

5. **The tests, through the runner.** The part's test command (§S3) becomes:

   ```yaml
   - name: Run the tests (hermetic)
     run: |
       python3 "$RUNNER_TEMP/crucible/clients/_crucible_hermetic.py" \
         --log-dir "$RUNNER_TEMP/hermetic/test" --port 3849 -- \
         <the part's test command>
   ```

The job keeps `runs-on: ubuntu-latest`, no `if:` and no `needs`. Its id is unchanged. The runner runs under the
image's `python3`: it is stdlib-only and needs 3.11 or later.

### §S2 — The pin

`modelb_axi/workflows.py` holds the `crucible-axi` version in one constant beside `ACTION_PINS`, at `0.5.0`, and every
rendered install step names it. Raising it is a Model B change. Projects pick it up through
`modelb-axi release-workflow` or `migrate`.

### §S3 — Each part's network steps and test command

| Part | Before the hermetic steps (network) | Test command inside the runner |
|---|---|---|
| python | the existing install step, then §S3.1's cache step | `env UV_CACHE_DIR="$RUNNER_TEMP/uv-cache" UV_OFFLINE=1 python -m unittest discover -s tests -t .` |
| bun | the existing `bun install --frozen-lockfile` | `bun test` |
| rust | **Fetch the locked dependencies:** `cargo fetch --locked` | `cargo test --workspace --locked --offline` |
| maven | **Build and test once online** (R5): `MAVEN_USER_HOME="$RUNNER_TEMP/m2-user" ./mvnw -B -Dmaven.repo.local="$RUNNER_TEMP/m2" verify` | `env MAVEN_USER_HOME="$RUNNER_TEMP/m2-user" ./mvnw -B -o -Dmaven.repo.local="$RUNNER_TEMP/m2" verify` |
| arduino | §S4's steps | `.github/scripts/ci-test` |

**§S3.1 — python's cache step,** exactly:

```yaml
- name: Cache the build backend
  run: |
    if python -c '
    import pathlib, sys, tomllib
    path = pathlib.Path("pyproject.toml")
    data = tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    sys.exit(0 if "build-system" in data else 1)
    '; then
      UV_CACHE_DIR="$RUNNER_TEMP/uv-cache" uv build --out-dir "$RUNNER_TEMP/warm-build"
    fi
```

It builds the project once, so uv's cache holds its build backend, and installs nothing, so CR-MDB-069 §S2's check
still holds. A project with no `[build-system]` runs nothing here.

**Two limits,** which the header states:
- python warms only the build backend for `uv`. A suite that builds with `pip`, or installs its package with runtime
  dependencies inside the run, gets nothing offline from this step.
- maven's online `verify` runs the suite once before the hermetic run, so the job takes the suite's time twice. The
  empty `HOME` hides `~/.m2`, so the wrapper's distribution and the local repository live under `$RUNNER_TEMP`, named
  the same way in both steps.

### §S4 — arduino's optional `ci-setup` (R3)

Today's single step, which checks `ci-test` and runs it, splits in two:
1. **The check stays outside the runner,** and runs first, so a missing `ci-test` fails before any network work.
   Missing or not executable fails naming it, as today.
2. **The run** moves inside the runner (§S1.5).

Between the check and the hermetic steps, the part runs `.github/scripts/ci-setup` when it exists. It fails naming
the script when it exists and is not executable:

```yaml
- name: Run the project's CI setup script, if any
  run: |
    if test -e .github/scripts/ci-setup; then
      if ! test -x .github/scripts/ci-setup; then
        echo "::error::.github/scripts/ci-setup is not executable"
        exit 1
      fi
      .github/scripts/ci-setup
    fi
```

**What `ci-setup` must do.** It installs into a store the runner keeps (`ARDUINO_DIRECTORIES_DATA`), or names its
stores for the later steps through `$GITHUB_ENV` and `$GITHUB_PATH` (for example `ARDUINO_DIRECTORIES_USER` for
libraries, which otherwise go under the hidden `HOME`). A variable it exports in its own process does not reach the
later steps.

`init`'s Setup task for arduino adds: "an optional executable `.github/scripts/ci-setup` runs first, outside the
hermetic runner, for anything that needs the network; it names its stores through `$GITHUB_ENV` and `$GITHUB_PATH`".
`release-check`
is unchanged: `ci-setup` is optional.

### §S5 — The header and the git-workflow skill

The header's comment block adds:
- each test job runs its tests through Crucible's hermetic runner, behind a tripwire on port 3849, and a deliberate
  trip proves the runner fires;
- every step that needs the network runs first;
- `crucible-axi` is pinned, and a newer one arrives when Model B renders the workflow again;
- §S3's two limits, and §S4's rule for `ci-setup`.

`skills-src/git-workflow/SKILL.md`'s paragraph on the release workflow's test jobs adds one sentence: they run their
tests through Crucible's hermetic runner, behind a tripwire, still without the stack's Crucible client.

### §S6 — Model B's own workflow

Model B's `.github/workflows/release.yml` is rendered again from `workflows-src` (`workflows.render(["python"],
["pypi", "npm:pi-package"], …)`), never hand-edited.

CR-MDB-068 §S7 stands: the suite step carries no `env:` key. `UV_CACHE_DIR` and `UV_OFFLINE` are cache settings set
inline inside the runner, not sandbox variables. `tests/test_ci_workflow.py`'s step-order, suite and sandbox checks
read the runner step.

## Non-goals

- **The client's `--hermetic`** for agent runs and the pre-merge gate (R4).
- **A clients-only install** (R6).
- **Crucible's unit-tier dependency verdict** (`unit-check.sh`, `unit-verdict.py`): not shipped in 0.5.0.
- **macOS and Windows runners:** the runner refuses them.
- **Other tripwire ports.** The standalone runner guards only the ports it is given. A project's `crucible.toml`
  `[client] url` port and its `[hermetic] tripwires` are not guarded; the rendered port is 3849.
- **The limits §S3 states:** pip builds, and maven's double run.
- **Existing projects** get the hermetic jobs when they run `modelb-axi release-workflow` or `migrate`.

## Acceptance criteria

- **AC1:** for every stack, the rendered test job carries §S1's steps in order, after every network step, with
  §S1.5's runner step around that part's command (§S3). Asserted on `workflows.render`'s output, exactly, for each
  stack. The install, sysctl, probe and runner steps are asserted on the render only, never run by the suite.
- **AC2:** every rendered install step names `crucible-axi==0.5.0`, from §S2's one constant. Changing the constant
  changes every rendered install step. Tested on the render.
- **AC3:** §S3's network steps and test commands, exactly, per part, with §S3.1's cache step verbatim. Two things are
  also tested:
  - the cache step, run with a stub `uv` on `PATH`, builds with `[build-system]` and runs nothing without it;
  - CR-MDB-069 §S2's check passes on the render.
- **AC4:** the arduino job's two project steps, run as `ci-test`'s check is run today, behave as follows:
  - the `ci-test` check fails naming it when it is missing or not executable;
  - `ci-setup` runs when it exists, fails naming it when it is not executable, and is skipped when absent.

  Only these two project steps are run. Today's test that runs `ci-test` and reads its status is retired, because the
  wrapped run is asserted on the render (AC1). `init`'s arduino Setup task names `ci-setup` and `$GITHUB_ENV`,
  tested on `init`'s output.
- **AC5:** Model B's `release.yml` equals the render, and `test_ci_workflow`'s migrated checks pass on it. Tested.
- **AC6:** the header states §S5, asserted exactly on `workflows.render`'s output. The git-workflow skill carries
  its sentence (reviewed).
- **AC7:** no test job gains an `if:` or a `needs`, and every publish job still needs every test job. Tested by the
  existing checks.

## Cycles

1. **The common steps, the pin, python and Model B's own workflow (§S1, §S2, §S3 python, §S5, §S6)** — red-green.
2. **bun, rust and maven (§S3)** — red-green.
3. **arduino's `ci-setup` (§S4)** — red-green.
4. **VERIFY.**

## Test scope

These modules, and every module that reads `workflows-src/` or the rendered workflow:
- `tests.test_rendered_release_workflow`
- `tests.test_workflow_render`
- `tests.test_init_release_workflow`
- `tests.test_release_check`
- `tests.test_ci_workflow`
- `tests.test_release_rehearsal`
- `tests.test_release_workflow_verb`
- `tests.test_install_guide`
- `tests.test_suite_hygiene`
