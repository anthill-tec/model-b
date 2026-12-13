---
name: crucible-report-rust
description: Ingest Rust/Cargo test results (streamed through nextest + llvm-cov lcov) and compile errors (rustc parser) to Crucible. Use after every cargo test or check run.
metadata:
  author: Crucible
  version: 0.1.0
---

# Crucible Report — Rust / Cargo

`~/.crucible/clients/rust-crucible.py` is the CLI client — it runs cargo AND ingests to the
Crucible v2 API in one call under your agent id; every Crucible call goes
through it. The agent MUST pass its own agent ID explicitly — no shell env vars
for identity.

That path is the default location of Crucible's installed clients: the client
is listed in `~/.crucible/crucible-clients.json` and installed by Crucible's own
installer, and it is not shipped, vendored or maintained by Model B.

> **MANDATORY for every test run:** run the tests **through `rust-crucible.py`**
> (`test` for a targeted run, `regression-ingest` for the coverage gate). Never
> invoke `cargo nextest` directly.

## Workflow context (env convention)

Every ingest is stamped with its `tier` (`unit` for targeted runs,
`regression` for the coverage gate) and workflow context read from the
environment — set these on every call so runs land on the right cycle:

| Env var | Meaning |
|---------|---------|
| `WORKFLOW_CYCLE` | Cycle label string → `context.cycle` |
| `WORKFLOW_WAVE` | Optional wave number |
| `WORKFLOW_ROLE` | Optional role/track label |

## Usage — the client, that's it

### Lifecycle

```bash
python3 ~/.crucible/clients/rust-crucible.py register --agent CR-<ACRONYM>-<n>-<cycle>-RED --role RED --cycle <cycleId>
# ... work ...
python3 ~/.crucible/clients/rust-crucible.py unregister --agent CR-<ACRONYM>-<n>-<cycle>-RED
```

### 1. After/for any targeted run (RED / GREEN / FIX — tier: unit)

```bash
WORKFLOW_CYCLE="my cycle label" \
python3 ~/.crucible/clients/rust-crucible.py test --crate <crate> --agent CR-<ACRONYM>-<n>-<cycle>-RED
```

Runs the crate's tests with nextest and streams the run to the board as it goes,
in nextest's own event format. Every run streams through cargo-nextest 0.9.130 or later; an
older one is refused.

`auto-ingest` is recovery only: it re-ingests the report a client run produced
when that run's own ingest failed — a fresh JUnit report under
`target/nextest/<profile>/` → ingest as tests; none →
the crate's compile errors → ingest as rustc compile errors. It is not a run path:

```bash
# recovery only: re-ingest the report a client run produced when that run's ingest failed
python3 ~/.crucible/clients/rust-crucible.py auto-ingest --agent CR-<ACRONYM>-<n>-<cycle>-RED --crate <crate>
```

### 2. After a full regression (post-merge / orchestrator — tier: regression)

The full regression is the orchestrator's. A phase agent, VERIFY included, runs
only its own tests with `test`, as the sub-agent procedure's § Test scope says.

```bash
WORKFLOW_CYCLE="my cycle label" \
python3 ~/.crucible/clients/rust-crucible.py regression-ingest --agent <orchestrator-id> --crates <crate-a>,<crate-b>
```

Runs: clean → the tests under llvm-cov with nextest, streamed → the lcov report
filed with the run, for the board to decode.

### 3. Compile-only gates

```bash
python3 ~/.crucible/clients/rust-crucible.py check --crate <crate> --agent CR-<ACRONYM>-<n>-<cycle>-GREEN
```

Runs a cargo compile check and ingests stderr as rustc compile errors when it fails.

### The tier verbs

```bash
python3 ~/.crucible/clients/rust-crucible.py unit --crate <crate> --agent CR-<ACRONYM>-<n>-<cycle>-GREEN
python3 ~/.crucible/clients/rust-crucible.py integration --crate <crate> --agent CR-<ACRONYM>-<n>-<cycle>-GREEN
```

`unit` runs the crate's lib, bin and proc-macro tests, and `integration` only its
`tests/` targets. A declared `[profile.unit]` or `[profile.integration]` in
`.config/nextest.toml` runs instead, and an explicit `--profile` against it is
refused. `e2e` runs only with a declared tier (`tier-run-undeclared` without
one) and takes no `--profile`. A selection that lists no test is refused
(`tier-selection-empty`).

### 4. The pre-merge gate (orchestrator only)

`pre-merge-gate` runs fail-fast lint → unit-check → `workspace-regression` with
coverage. Its first stage is `stage: "lint"` (formerly `clippy`): the project's
`[lint]` table, else `cargo clippy --workspace --all-targets --all-features -- -D
warnings`; a failing lint stage aborts the gate with `lint-gate-abort`.
`--skip-lint` skips it (`--skip-clippy` is its alias). Read the envelope's
`passed=`/`failed=` counts, never the exit code alone: a gate whose only run
fails answers `ok: false` (`gate-suite-failed`, or `gate-suite-unreported` for
a run filed with no counts) while its exit is unchanged. `--scope` runs only the
declared suites the change's `[gate.scope]` map selects (with no map, each suite
narrowed to the crates the change reaches), each on its own and without
coverage, stating the answer as `scopeSelection`; a full gate states what it
would select as `wouldScope` when the project declares the map. `--hermetic`
runs the tests inside an unprivileged user and network namespace (loopback
only), with an empty `HOME`.

### Quick Reference

| When | Call | What it does |
|------|------|-------------|
| RED agent wrote tests | `test` | Runs + streamed ingest |
| GREEN agent made tests pass | `test` | Runs + streamed ingest |
| FIX agent applied fixes | `test` | Runs + streamed ingest |
| VERIFY agent checked the feature | `test` | Runs + streamed ingest (sub-agent procedure § Test scope) |
| Orchestrator / post-merge | `regression-ingest` | Clean + coverage + streamed ingest |

## Report Locations

| Artifact | Path | Generated by |
|----------|------|-------------|
| JUnit XML (recovery) | `target/nextest/ci/junit.xml`, else `target/nextest/default/junit.xml` | a nextest profile that writes a JUnit report; read only by `auto-ingest` (a streamed run moves its own report aside) |
| lcov coverage | `target/lcov.info` | the client's `regression-ingest` or `workspace-regression` run (llvm-cov's lcov report) |
| Compiler output | `/tmp/rustc-output.txt` | `cargo check 2>&1 > /tmp/rustc-output.txt` |

## Rules

- **Every test run gets ingested** — RED, GREEN, regression, compile failure
- **Register before first ingest, unregister when done** — between runs, ingest is the heartbeat; no ping loop
- **Use the client for ALL Crucible calls** — never a hand-made HTTP call
- **Pass agent id explicitly** — never rely on env vars for agent identity
- **Endpoint routing is mandatory — use the RIGHT endpoint for each scenario:**
  - **Tests didn't compile** → `/api/v2/runs/compile` with `format: "rustc"` and `errors` (raw stderr). Shows in the **compile panel**. No tests ran, so there are no test results to report.
  - **Tests compiled and ran** (pass or fail) → `/api/v2/runs`, streamed with `codec: "nextest"` (`auto-ingest`'s recovery: `codec: "junit"`). Shows in the **test results panel**. Even if all tests fail, they still ran — report them as test results, NOT compile errors.
  - **NEVER send test results to `/api/v2/runs/compile`** — that panel is for compiler errors only
  - **NEVER send compile errors to `/api/v2/runs`** — 0/N test results are logically inconsistent when tests never ran
  - The client routes this itself; on recovery, `auto-ingest` re-ingests along the same split: a JUnit report exists → `/api/v2/runs`, none → `/api/v2/runs/compile`
- **Coverage ONLY on full green regression** — ingest coverage ONLY when ALL tests across ALL crates pass (zero failures). Even 1 failure in 1 crate = no coverage; the server also discards coverage on failing runs as a safety net.
- **Read the responses** — every JSON reply carries `help` hints; GETs also serve compact TOON (`?fmt=toon` or `Accept: text/toon`) for cheap reads.

## API Endpoint Reference

| Endpoint | Method | When to use |
|----------|--------|-------------|
| `/api/v2/runs` | POST | Tests compiled and ran (pass or fail) — codec + data or dataPath; a regression's coverage travels in the same request, decoded by the board |
| `/api/v2/runs/parsed` | POST | A tripwire-hit run's counts stated outright, when its runner wrote no report it could file |
| `/api/v2/runs/compile` | POST | Tests FAILED TO COMPILE — compiler errors only (format: "rustc") |
| `/api/v2/agents/register` | POST | Register/touch agent (upsert) |
| `/api/v2/agents/unregister` | POST | Unregister agent (requires agentId + projectKey) |
| `/api/v2/agents` | GET | List agents (optional ?project filter) |
| `/api/v2/events` | GET | List events (optional ?project, ?limit) |
| `/api/v2/projects` | GET/POST | List / create projects |
