---
name: crucible-report-java
description: Ingest Quarkus/Java test results (surefire + JaCoCo) to Crucible. Use after every Maven test run — RED, GREEN, or regression.
metadata:
  author: Crucible
  version: 0.1.0
---

# Crucible Report — Quarkus / Java

`~/.crucible/clients/mvn-crucible.py` is the CLI client — it runs Maven AND ingests to the
Crucible v2 API in one call under your agent id (tiers: `unit` / `module` /
`integration` / `e2e` / `bdd` / `regression`, plus `compile`, `lint`,
`docker-up`/`docker-down`, `pre-merge-gate`, the read verbs `runs`/`run` and
`release-notes`, and `auto-ingest` for recovery only). Run `<verb> --help` for a
verb's own flags.

That path is the default location of Crucible's installed clients: the client
is listed in `~/.crucible/crucible-clients.json` and installed by Crucible's own
installer, and it is not shipped, vendored or maintained by Model B.

## Workflow context (env convention)

Every ingest is stamped with its `tier` and workflow context read from the
environment — set these on every call so runs land on the right cycle:

| Env var | Meaning |
|---------|---------|
| `WORKFLOW_CYCLE` | Cycle label string → `context.cycle` |
| `WORKFLOW_WAVE` | Optional wave number |
| `WORKFLOW_ROLE` | Optional role/track label |

## Quarkus / Java

### Lifecycle

```bash
python3 ~/.crucible/clients/mvn-crucible.py register --agent AGENT_ID --role RED --cycle <cycleId>
# ... work ...
python3 ~/.crucible/clients/mvn-crucible.py unregister --agent AGENT_ID
```

### Targeted Run (RED or GREEN — NEVER include coverage; tier: unit)

The client runs a clean Maven test build scoped to your SUT — the clean step
wipes `target/surefire-reports/` so only the SUT's XML exists, making the ingest
accurate. A compile failure is auto-routed to `/api/v2/runs/compile`.

```bash
WORKFLOW_CYCLE="my cycle label" \
python3 ~/.crucible/clients/mvn-crucible.py unit --test MyServiceTest --module <module> --agent AGENT_ID
```

**NEVER report coverage on targeted runs** — JaCoCo data from a single-class,
partial, or failed run is incomplete and misleading.

### Module / integration / E2E tiers

```bash
python3 ~/.crucible/clients/mvn-crucible.py module --module <module> --agent AGENT_ID
python3 ~/.crucible/clients/mvn-crucible.py integration --agent AGENT_ID
python3 ~/.crucible/clients/mvn-crucible.py e2e --agent AGENT_ID
```

- `module` runs `clean test -pl <module>`; it needs `--module` or a declared
  `module` profile, and refuses with neither (`tier-run-undeclared`).
- `integration` runs `clean verify` and files only failsafe's reports.
- `e2e` runs only the project's declared `e2e` profile (`-Pe2e`), and refuses
  with none (`tier-run-undeclared`); `--native` and `--failsafe-only` are runs
  of that profile.
- A `pom.xml` profile whose id is the tier takes the verb over, and a
  `--profile` that no `pom.xml` or `~/.m2/settings.xml` declares is refused.
- A tier run that selects no test is refused (`tier-selection-empty`).

### Regression Run (full suite; tier: regression)

```bash
WORKFLOW_CYCLE="my cycle label" \
python3 ~/.crucible/clients/mvn-crucible.py regression --coverage --agent AGENT_ID
```

Runs the full reactor's verify build and sends its results. Coverage is
measured only with `--coverage`: without it the whole suite runs coverage-free
and no coverage is measured or filed. With it, the build's JaCoCo CSVs are sent
with the results, on a red run as on a green one; the board discards a red
run's coverage.

### Lint and the gate

```bash
python3 ~/.crucible/clients/mvn-crucible.py lint --agent AGENT_ID
python3 ~/.crucible/clients/mvn-crucible.py pre-merge-gate --agent AGENT_ID
python3 ~/.crucible/clients/mvn-crucible.py pre-merge-gate --suites <target>,<target> --agent AGENT_ID
```

`lint` runs the linter the project's `crucible.toml` `[lint]` table declares and
files the result (without `--agent` it runs and posts nothing). The gate's stages,
in order: lint, unit-check, `docker-up`, the regression plus each declared suite it
does not run, `docker-down`. Its lint stage runs the same `[lint]` table; a project
that declares none has the stage skipped with a `lint-not-declared` warning.
`--suites` scopes the gate to the named declared suites (comma separated, no
spaces), recorded as a scoped gate. `--scope` instead runs only the declared
suites the change's `[gate.scope]` map selects, each on its own and without
coverage, stating the answer as `scopeSelection`; a full gate states what it
would select as `wouldScope` when the project declares the map. A gate whose
only run fails answers `ok: false` (`gate-suite-failed`, or
`gate-suite-unreported` for a run filed with no counts), its exit unchanged.
`--hermetic` runs the tests inside an unprivileged user and network namespace
(loopback only), with an empty `HOME`. `pre-merge-gate` takes no `--log`:
redirect its output to a file.

### Compile Failure

If Maven fails to compile (no surefire reports generated), the tier commands
ingest the compiler output automatically; standalone:

```bash
python3 ~/.crucible/clients/mvn-crucible.py compile --agent AGENT_ID
```

Crucible parses Maven/javac error output into structured per-file errors
(pattern: `[ERROR] /path/File.java:[line,col] message`) via
`POST /api/v2/runs/compile` with `format: "java"`. If parsing fails, raw
output is stored as fallback.

### Recovery after a failed ingest

`auto-ingest` is recovery only: it re-ingests the surefire report a client run
produced when that run's own ingest failed. It is not a run path.

```bash
python3 ~/.crucible/clients/mvn-crucible.py auto-ingest --module <module> --agent AGENT_ID
```

### Report Locations (Java / Maven)

| Artifact | Standard Path | Notes |
|----------|--------------|-------|
| Surefire XML | `target/surefire-reports/TEST-*.xml` | Generated by the client's `test` run (Maven Surefire) |
| JaCoCo CSV | `target/jacoco-report/jacoco.csv` | Check pom.xml — some projects use `target/site/jacoco/` |
| Build output | stdout/stderr | Captured by the client |

---

## Reading the board

No client verb lists or deletes events, and no example here sends a raw request to the
board. Read it with the client's read verbs, which post nothing and take no `--agent`:
`status` (the work in flight), `history` (past releases), `queue` (the CR queue),
`runs --cycle <id>` or `runs --release <label>` (a cycle's or a release's stored runs),
`run <event-id>` (one of them, by the `event` column `runs` lists) and
`release-notes --release <label>` (that release's notes section, drafted from the board).

---

## API Endpoint Reference

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/v2/runs` | POST | Ingest a run (codec + data or dataPath; the reports inline, coverage in the same request, decoded by the board) |
| `/api/v2/runs/parsed` | POST | A tripwire-hit run's counts stated outright, when its runner wrote no report it could file |
| `/api/v2/runs/compile` | POST | Ingest compile failure (errors string + format) |
| `/api/v2/agents/register` | POST | Register/touch agent (upsert; ingest is the heartbeat afterwards) |
| `/api/v2/agents/unregister` | POST | Unregister agent (requires agentId + projectKey) |
| `/api/v2/agents` | GET | List agents (optional ?project filter) |
| `/api/v2/events` | GET | List events (optional ?project, ?limit) |
| `/api/v2/projects` | GET/POST | List / create projects |

---

## Placeholders

Replace these in all commands:

| Placeholder | Meaning | Example |
|-------------|---------|---------|
| `PROJECT_KEY_UUID` | Crucible project key | `<project-key-uuid>` |
| `AGENT_ID` | Your agent ID from the prompt | `CR-<ACRONYM>-<n>-<cycle>-RED` |

## Rules

- **Never skip ingest** — every test run (RED, GREEN, regression) gets reported
- **Ingest RED and GREEN separately** — Crucible must show the RED→GREEN transition
- **Compile failures get ingested too** — `/api/v2/runs/compile`
- **Coverage ONLY from `regression --coverage`** — JaCoCo coverage is only accurate when the ENTIRE test suite runs AND passes; the board discards a red run's coverage, and a targeted or SUT-scoped run never measures it
- **Do NOT ingest coverage as a separate call** — `/api/v2/runs` takes `coverage` in the same request as the run, and the board decodes it
- **Always register before first ingest, unregister when done** — both require `agentId` + `projectKey`
- **`displayName` goes inside `identity` object** — top-level displayName is silently ignored
- **Read error responses and `help` hints** — they tell you exactly what's wrong and how to fix it
