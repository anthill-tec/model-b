# CR-MDB-114 — The rendered release workflow runs each test job hermetically, through Crucible's hermetic runner

**Status:** PENDING. Filed 2026-11-27 as a seed, by the user's ruling on Crucible's request #1702, which #1621
promised. Specified 2026-12-11 from the gap analysis and the user's rulings R1–R4. Pre-review: due, because it
changes the rendered workflow other projects run and its gap analysis needed the user's rulings.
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
- CR-MDB-068: the workflow's parts and their rendering.
- CR-MDB-069 §S2: no step installs a build frontend or backend.
- The installed 0.5.0 surfaces: `crucible-axi install --help` and `_crucible_hermetic.py --help`, the manifest
  `~/.crucible/crucible-clients.json` and the 0.5.0 release notes.

## Context

Crucible 0.5.0 ships a hermetic runner, `_crucible_hermetic.py`, with `_crucible_tripwire.py`, among its installed
clients. It runs a command in a new unprivileged user and network namespace:
- only `lo` is up and every capability is dropped;
- `HOME` is an empty directory under `--log-dir`;
- the `XDG_*` and operator registry variables are unset, and `DOCKER_HOST` points nowhere;
- the toolchain stores (`CARGO_HOME`, `RUSTUP_HOME`, `ARDUINO_DIRECTORIES_DATA`, `PLAYWRIGHT_BROWSERS_PATH`) default
  to the original home's.

A tripwire listens on each `--port` and answers 503. The runner exits 99 on any hit, 90–95 on a setup failure, and
otherwise with the command's own code. It needs no board.

The release workflow Model B renders runs each stack's tests directly. A test that reaches an operator's board or the
network passes silently. Crucible asks (#1702) that each test step run through the hermetic runner, as its own CI
does.

**Measured at gap analysis (2026-12-11):**
- A deliberate trip through the installed runner: exit 99 and a `HIT … port=3849 … cmd=curl …` line.
- Model B's suite under the client's `test --hermetic`: no tripwire hit, but 16 failures and errors. Every one builds
  or installs Model B's package through `uv`, which fetches the build backend `hatchling` from PyPI, and the namespace
  has no route.
- The same 12 modules, with uv's cache warmed outside the namespace by `uv build`, then run inside it with that cache
  and `UV_OFFLINE=1`: 1195 results, 0 failed, 3 skipped.

## User rulings (2026-12-11)

- **R1:** the rendered workflow installs `crucible-axi` at a pinned version. A project picks up a newer Crucible when
  Model B renders the workflow again.
- **R2:** all five test parts go hermetic in this CR: python, bun, rust, maven and arduino.
- **R3:** arduino's job splits into an optional project `ci-setup`, run outside the namespace, and `ci-test`, run
  inside it.
- **R4:** agent briefs and the pre-merge gate do not use the client's `--hermetic` in this CR. Revisit once Model B's
  wheel-building tests run offline.

Decided at gap analysis by the orchestrator:
- **The install route** is the one `crucible-axi install --help` documents, run through `uv tool run`, so no
  `PATH` setup is needed. It also provisions Bun and Crucible's server, never starting either, so CI stays
  board-free. A clients-only install does not exist.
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

3. **Allow unprivileged user namespaces:**

   ```yaml
   - name: Allow unprivileged user namespaces (the hermetic runner)
     run: sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0
   ```

4. **The deliberate trip.** It passes only on exit 99 and a `port=3849` line naming the probe:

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
         echo "::error::the hermetic runner exited $status, not the HIT code 99"
         exit 1
       fi
       if ! grep -E '^HIT .* port=3849 .*hermetic-trip-probe' "$log/tripwire.log"; then
         echo "::error::no port=3849 tripwire line names the probe"
         exit 1
       fi
   ```

5. **The tests, through the runner.** The part's test command (§S3) becomes:

   ```yaml
   run: |
     python3 "$RUNNER_TEMP/crucible/clients/_crucible_hermetic.py" \
       --log-dir "$RUNNER_TEMP/hermetic/test" --port 3849 -- \
       <the part's test command>
   ```

The job keeps `runs-on: ubuntu-latest`, no `if:` and no `needs`. Its id is unchanged.

### §S2 — The pin

`modelb_axi/workflows.py` holds the `crucible-axi` version in one constant beside `ACTION_PINS`, at `0.5.0`, and every
rendered install step names it. Raising it is a Model B change. Projects pick it up through
`modelb-axi release-workflow` or `migrate`.

### §S3 — Each part's network steps and test command

| Part | Before the hermetic steps (network) | Test command inside the runner |
|---|---|---|
| python | the existing install step, then **Cache the build backend**: when `pyproject.toml` declares `[build-system]`, `UV_CACHE_DIR="$RUNNER_TEMP/uv-cache" uv build --out-dir "$RUNNER_TEMP/build-backend"` | `env UV_CACHE_DIR="$RUNNER_TEMP/uv-cache" UV_OFFLINE=1 python -m unittest discover -s tests -t .` |
| bun | the existing `bun install --frozen-lockfile` | `bun test` |
| rust | **Fetch the locked dependencies:** `cargo fetch --locked` | `cargo test --workspace --locked --offline` |
| maven | **Resolve the dependencies:** `MAVEN_USER_HOME="$RUNNER_TEMP/m2-user" ./mvnw -B -Dmaven.repo.local="$RUNNER_TEMP/m2" dependency:go-offline` | `env MAVEN_USER_HOME="$RUNNER_TEMP/m2-user" ./mvnw -B -o -Dmaven.repo.local="$RUNNER_TEMP/m2" verify` |
| arduino | §S4's optional `ci-setup`, then the existing check that `ci-test` is executable | `.github/scripts/ci-test` |

- **python.** The cache step only builds; it installs no frontend or backend, so CR-MDB-069 §S2's check still holds.
  A suite that builds with `pip` rather than `uv` gets no offline backend from this step; the header says so.
- **maven.** The empty `HOME` hides `~/.m2`, so the wrapper's distribution and the local repository live under
  `$RUNNER_TEMP`, named the same way in both steps. `dependency:go-offline` can miss a plugin Maven resolves only when
  it runs (a surefire provider, for one). A project hit by this adds what it needs to its POM. The header says so.

### §S4 — arduino's optional `ci-setup` (R3)

Before the hermetic steps, the arduino part runs `.github/scripts/ci-setup` when it exists, and fails naming it when
it exists and is not executable:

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

`ci-test`'s existing check (missing or not executable fails naming it) runs before the hermetic steps. `init`'s Setup
task for arduino adds: "an optional executable `.github/scripts/ci-setup` runs first, outside the hermetic runner, for
anything that needs the network". `release-check` is unchanged: `ci-setup` is optional.

### §S5 — The header

The header's comment block adds:
- each test job runs its tests through Crucible's hermetic runner, behind a tripwire on port 3849, and a deliberate
  trip proves the runner fires;
- every step that needs the network runs first;
- `crucible-axi` is pinned, and a newer one arrives when Model B renders the workflow again;
- §S3's two limits (python's pip builds, maven's lazily resolved plugins).

### §S6 — Model B's own workflow

Model B's `.github/workflows/release.yml` is rendered again from `workflows-src` (`workflows.render(["python"],
["pypi", "npm:pi-package"], …)`), never hand-edited. `tests/test_ci_workflow.py`'s checks of that file move to its new
steps.

## Non-goals

- **The client's `--hermetic`** for agent runs and the pre-merge gate (R4).
- **Crucible's unit-tier dependency verdict** (`unit-check.sh`, `unit-verdict.py`): not shipped in 0.5.0.
- **macOS and Windows runners:** the runner refuses them.
- **A project's own `[hermetic] tripwires`:** the standalone runner reads none, and the rendered port is 3849.
- **Offline `pip` builds** and **every lazily resolved Maven plugin:** documented limits (§S3).
- **Existing projects** get the hermetic jobs when they run `modelb-axi release-workflow` or `migrate`.

## Acceptance criteria

- **AC1:** for every stack, the rendered test job carries §S1's steps in order, after every network step, with
  §S1.5's runner line around that part's command (§S3). Asserted on `workflows.render`'s output, exactly, for each
  stack.
- **AC2:** every rendered install step names `crucible-axi==0.5.0`, from §S2's one constant. Changing the constant
  changes every rendered install step. Tested on the render.
- **AC3:** §S3's network steps and test commands, exactly, per part. The python cache step builds and installs
  nothing, so CR-MDB-069 §S2's check passes. Tested on the render.
- **AC4:** the arduino job runs `ci-setup` when it exists, fails naming it when it is not executable, and skips it
  when it is absent. Tested by running the rendered step, as `ci-test`'s check is tested today. `init`'s arduino Setup
  task names `ci-setup` (tested on `init`'s output).
- **AC5:** Model B's `release.yml` equals the render, and `test_ci_workflow`'s checks pass on it. Tested.
- **AC6:** the header states §S5. (Reviewed.)
- **AC7:** no test job gains an `if:` or a `needs`, and every publish job still needs every test job. Tested by the
  existing checks.

## Cycles

1. **The hermetic test jobs (§S1–§S3, §S5, §S6)** — red-green.
2. **arduino's `ci-setup` (§S4)** — red-green.
3. **VERIFY.**

## Test scope

`tests.test_rendered_release_workflow`, `tests.test_workflow_render`, `tests.test_init_release_workflow`,
`tests.test_release_check`, `tests.test_ci_workflow`, `tests.test_release_rehearsal`, `tests.test_release_workflow_verb`,
`tests.test_install_guide`, and every module that reads `workflows-src/` or the rendered workflow.
