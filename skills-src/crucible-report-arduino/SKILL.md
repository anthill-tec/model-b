---
name: crucible-report-arduino
description: Ingest Arduino-firmware test results (native host g++ JUnit XML) and arduino-cli compile failures to Crucible. Use after every native firmware test run — RED, GREEN, or regression.
metadata:
  author: Crucible
  version: 0.1.0
---

# Crucible Report — Arduino firmware

`~/.crucible/clients/arduino-crucible.py` is the CLI client — it runs the native host tests
with their JUnit build target AND ingests to the Crucible v2 API in one call under
your agent id. Beside the run verbs it has `check`/`compile`, `lint`,
`pre-merge-gate`, the read verbs `runs`/`run` and `release-notes`, and
`auto-ingest` for recovery only; run `<verb> --help` for a verb's own flags.

That path is the default location of Crucible's installed clients: the client
is listed in `~/.crucible/crucible-clients.json` and installed by Crucible's own
installer, and it is not shipped, vendored or maintained by Model B.

> **MANDATORY for every test run:** run the tests **through the client**
> (`test`/`unit` for a targeted run, `regression` for the gate). Never invoke
> `make junit` directly.

## Workflow context (env convention)

A tier verb stamps its ingest with its own `tier` (`unit` from the `unit` verb,
`regression` from `regression` and the gate); the `test` verb states no tier, so
the board applies its own default. The client forwards workflow context read from the
environment — set these on every call so runs land on the right cycle:

| Env var | Meaning |
|---------|---------|
| `WORKFLOW_CYCLE` | Cycle label string → `context.cycle` |
| `WORKFLOW_WAVE` | Optional wave number |
| `WORKFLOW_ROLE` | Optional role/track label |

## Arduino firmware

### Lifecycle

```bash
python3 ~/.crucible/clients/arduino-crucible.py register --agent AGENT_ID --role RED --cycle <cycleId>
# ... work ...
python3 ~/.crucible/clients/arduino-crucible.py unregister --agent AGENT_ID
```

### Targeted Run (RED or GREEN — no coverage; no tier stated)

```bash
WORKFLOW_CYCLE="my cycle label" \
python3 ~/.crucible/clients/arduino-crucible.py test --agent AGENT_ID
```

Runs the native host suite through its JUnit build target and POSTs the JUnit report inline to
`/api/v2/runs`, where the board decodes it (or `/api/v2/runs/compile` when the suite fails to
build). `/api/v2/runs/parsed` is only the tripwire's route: a hermetic run that caught a
tripwire hit and left no report to file is filed there, its counts stated outright.
A run that must be reported as `unit` goes through the `unit` verb (below), not `test`.
Use `--dir tests/native-mock` to target the ArduinoFake L2 tier instead of the
default `tests/native`.

### Tier verbs

```bash
python3 ~/.crucible/clients/arduino-crucible.py unit --agent AGENT_ID          # make junit in tests/native
python3 ~/.crucible/clients/arduino-crucible.py integration --agent AGENT_ID   # make junit in tests/sim
python3 ~/.crucible/clients/arduino-crucible.py e2e --agent AGENT_ID           # make junit in tests/hil
```

A `junit-<tier>` target declared in `tests/native/Makefile` runs instead of the
tier's directory. A tier with neither its directory nor a declared target answers
`tier-run-undeclared`. A run whose reports hold no case, or only skipped ones (a
`tests/hil` run with no board attached among them), is refused with
`tier-selection-empty` and files nothing.

### Regression Run (full native suite; tier: regression)

```bash
WORKFLOW_CYCLE="my cycle label" \
python3 ~/.crucible/clients/arduino-crucible.py regression --coverage --agent AGENT_ID
```

Coverage is measured only with `--coverage`: without it the whole suite runs
coverage-free and no coverage is measured or filed. The board discards a red
run's coverage.

### Compile gate (arduino-cli)

```bash
python3 ~/.crucible/clients/arduino-crucible.py check --agent AGENT_ID    # arduino-cli compile → /api/v2/runs/compile on failure
# recovery only: re-ingest the report a client run produced when that run's ingest failed
# (`test --agent X` writes its report to test-reports/X; auto-ingest reads tests/native/reports unless told)
python3 ~/.crucible/clients/arduino-crucible.py auto-ingest --agent AGENT_ID --reports $PWD/test-reports/AGENT_ID
```

`auto-ingest` is recovery only: it re-ingests the native report a client run
produced when that run's own ingest failed. It is not a run path.

### Pre-merge gate

```bash
python3 ~/.crucible/clients/arduino-crucible.py lint --agent AGENT_ID            # the project's [lint] table, filed
python3 ~/.crucible/clients/arduino-crucible.py pre-merge-gate --agent AGENT_ID  # compile → lint → unit-check → regression --coverage
python3 ~/.crucible/clients/arduino-crucible.py pre-merge-gate --suites <target>,<target> --agent AGENT_ID
```

The gate's lint stage runs the linter the project's `crucible.toml` `[lint]` table
declares (clang-tidy, say); a project that declares none has the stage skipped with
a `lint-not-declared` warning. `--suites` scopes the gate to the named declared
suites (comma separated, no spaces), recorded as a scoped gate. `--scope` instead
runs only the declared suites the change's `[gate.scope]` map selects, each on its
own and without coverage, stating the answer as `scopeSelection`; a full gate states
what it would select as `wouldScope` when the project declares the map. A gate
whose only run fails answers `ok: false` (`gate-suite-failed`, or
`gate-suite-unreported` for a run filed with no counts), its exit unchanged.
`--hermetic` runs the tests inside an unprivileged user and network namespace
(loopback only), with an empty `HOME`. `pre-merge-gate` takes no `--log`: redirect
its output to a file.

## Reading the board

The read verbs post nothing and take no `--agent`: `runs --cycle <id>` or
`runs --release <label>` lists a cycle's or a release's stored runs, `run <event-id>`
shows one of them, and `release-notes --release <label>` drafts that release's notes
section from the board.

## Rules

- **Never skip ingest** — every test run (RED, GREEN, regression) gets reported
- **Ingest RED and GREEN separately** — Crucible must show the RED→GREEN transition
- **Compile failures get ingested too** — `arduino-cli` compile → `/api/v2/runs/compile`
- **Coverage ONLY from `regression --coverage`** — targeted/partial/failing runs produce misleading coverage; the board discards a red run's coverage
- **Always register before first ingest, unregister when done** — both require `agentId` + `projectKey`
- **Native tests cover PURE modules only** — hardware modules go to the ArduinoFake (`tests/native-mock`) or HIL tiers
- **Read error responses and `help` hints** — they tell you exactly what's wrong and what to do next

## Placeholders

| Placeholder | Meaning | Example |
|-------------|---------|---------|
| `AGENT_ID` | Your agent ID from the prompt | `CR-<ACRONYM>-<n>-<cycle>-RED` |
