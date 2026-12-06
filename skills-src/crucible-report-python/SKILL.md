---
name: crucible-report-python
description: Run Python tests through Crucible's python client, which ingests the results (unittest streamed through the client's own runner, or pytest's JUnit report; coverage.py) and import/syntax errors. Use for every Python test run — RED, GREEN, or regression.
metadata:
  author: Crucible
  version: 0.1.0
---

# Crucible Report — Python

Python parallel of `crucible-report-rust` / `crucible-report-bun`. `~/.crucible/clients/python-crucible.py`
is the CLI client; every Crucible call goes through it. Tests run under **unittest** by default, or
under **pytest** when the project declares it; coverage via **coverage.py**. Pass the agent ID and
the project directory explicitly — no shell env vars for identity.

That path is the default location of Crucible's installed clients: the client
is listed in `~/.crucible/crucible-clients.json` and installed by Crucible's own
installer, and it is not shipped, vendored or maintained by Model B.

> **MANDATORY for every test run:** run the tests **through `python-crucible.py`**
> (`test` for a targeted run, `regression` for the full suite, `pre-merge-gate` for the gate) — it
> runs the tests AND ingests in ONE call under your agent id. Never invoke a test runner directly.

## The runner

- **unittest (the default).** The client runs the suite through its own runner, which streams the
  run to the board while it works and closes the run when the suite ends. A unittest run writes no
  `TEST-*.xml` report and prints no `ingest junit:` line: its record is the event stream the runner
  writes into the agent's reports directory (`test-reports/<agent>/crucible-events.ndjson`), and
  the client prints one `ingest:` line with the run's counts. The runner needs only the standard
  library (Python 3.12 or later).
- **pytest.** A pytest project declares `[python] runner = "pytest"` in its own `crucible.toml` (a
  run may pass `--runner pytest` instead). A pytest run still writes its JUnit report, which the
  client sends with the run; the interpreter must have pytest (and coverage.py for coverage).
- **The interpreter:** `--python`, else `$PY_CRUCIBLE_PYTHON`, else `<project>/.venv/bin/python`
  when it exists, else the interpreter running the client.
- **The reports directory:** `test-reports/<agent>` for a run with `--agent`, wiped before each run
  so only that run's record is ingested; `--reports` names another.

## Run + ingest through `python-crucible.py`

The client handles the run and its ingest in one call.
```bash
# register / unregister the agent (a TDD role binds its server-assigned cycle)
python3 ~/.crucible/clients/python-crucible.py register --agent CR-<ACRONYM>-<n>-<cycle>-RED --role RED --cycle <cycleId> --project-dir $PWD
python3 ~/.crucible/clients/python-crucible.py unregister --agent CR-<ACRONYM>-<n>-<cycle>-RED --project-dir $PWD
# targeted RED/GREEN run + ingest (dotted test path)
python3 ~/.crucible/clients/python-crucible.py test --tests tests.test_<module> --agent CR-<ACRONYM>-<n>-<cycle>-RED --project-dir $PWD
# full suite (tier regression); --coverage measures it with coverage.py
python3 ~/.crucible/clients/python-crucible.py regression --coverage --agent <orchestrator-id> --project-dir $PWD
# the orchestrator's gate: check, lint, unit-check, then the declared suites or the covered regression
python3 ~/.crucible/clients/python-crucible.py pre-merge-gate --agent <orchestrator-id> --project-dir $PWD
# syntax gate (compile errors → /api/v2/runs/compile)
python3 ~/.crucible/clients/python-crucible.py check --project-dir $PWD
# recovery only: re-ingest the JUnit report a pytest run produced when that run's ingest failed
python3 ~/.crucible/clients/python-crucible.py auto-ingest --agent CR-<ACRONYM>-<n>-<cycle>-RED --reports $PWD/test-reports/CR-<ACRONYM>-<n>-<cycle>-RED --project-dir $PWD
```
The script reads `CRUCIBLE_PROJECT_KEY` from `<project-dir>/.env`, and reaches the board the
project's `crucible.toml` (else the install's) declares in `[client] url`.

`auto-ingest` is recovery only: it re-ingests the report a client run produced when that run's
own ingest failed. It is not a run path, and a unittest run, whose record was streamed, leaves no
JUnit report for it to read.

## The gate's tier dispatch

`pre-merge-gate` runs the suites the project's `crucible.toml` declares, each its own run, or a
`regression` with coverage when none is declared. The suites are the `[targets]` table's
entries, one `[targets."<tier>"]` or `[targets."<tier>/<label>"]` each, naming `framework`
(unittest or pytest), `start_dir` and, optionally, `pattern`; the gate composes them, runs
each alone under its key's tier with `e2e` excluded, and refuses a malformed entry before
anything runs. A project that declares none keeps its one whole-suite gate. A declared unittest suite runs as a unittest
discover script over its `<dir>/<tier>` as that tier's verb, without a top-level directory, so a
test module imports the project's own test package and never puts its own directory on `sys.path`.

`pre-merge-gate --scope` runs only the declared suites the change's `[gate.scope]` map selects,
each on its own and without coverage, stating the answer as `scopeSelection`; a full gate states
what it would select as `wouldScope` when the project declares the map. A gate whose only run
fails answers `ok: false` (`gate-suite-failed`, or `gate-suite-unreported` for a run filed with
no counts), its exit unchanged. `--hermetic` runs the tests inside an unprivileged user and
network namespace (loopback only), with an empty `HOME`.

## Coverage

- **The source:** the project's coverage config (`[tool.coverage.run]` in `pyproject.toml`, or
  `.coveragerc`) decides what is measured; with nothing declared there the client measures the
  project root and warns `coverage-source-undeclared`.
- **Stale data:** the client erases the previous run's coverage data itself before a coverage run.
- **Subprocesses:** scripts the tests run as subprocesses are measured only with coverage.py 7.14 or
  later and `patch = ["subprocess"]` in the project's coverage config.
- **The report:** `coverage.lcov`, beside the coverage data in the agent's reports directory,
  travels with the run's close for the board to decode.

## Endpoint routing (same discipline as the rust skill)
- **Tests ran** (pass OR fail) → `/api/v2/runs`: a unittest run is streamed and closed there with
  its event-stream codec; a pytest run sends its JUnit report there. Even an all-fail RED that
  *ran* is a test run, not compile.
- **Import / syntax failure** (no tests ran) → `/api/v2/runs/compile` `format:"python"` + `errors`
  (the runner's captured output). Compile panel.
- **A run whose runner wrote no report it could file**, when the client caught a tripwire hit →
  `/api/v2/runs/parsed`, its counts and tree stated outright.
- **NEVER** send test results to `/api/v2/runs/compile`, or compile errors to `/api/v2/runs`.
- **Coverage ONLY on a full green regression** — `regression --coverage` and the gate measure it;
  any failure ⇒ no coverage (the server also discards it as a safety net).

## Rules
- **Every run ingested** — RED, GREEN, regression, import error. An unreported RED reads as "skipped TDD".
- **Register before first ingest, unregister when done.** Between runs, ingest is the heartbeat — no ping loop.
- **The client for all Crucible calls** (never a hand-made HTTP call); pass the agent id + `--project-dir` explicitly.
- Agent naming: `CR-<ACRONYM>-<n>-<cycle>-<ROLE>` for phase agents; the orchestrator's own id for the gate.
- Responses carry `help` hints; GETs also serve compact TOON (`?fmt=toon`).

## API endpoint reference
| Endpoint | Method | When |
|---|---|---|
| `/api/v2/runs` | POST | tests ran (pass/fail) — a streamed unittest run's close, or a pytest run's JUnit report |
| `/api/v2/runs/parsed` | POST | a tripwire-hit run's counts stated outright, when it left no report to file |
| `/api/v2/runs/compile` | POST | import/syntax failure — `format:python` + `errors` |
| `/api/v2/agents/register` | POST | register/touch (upsert; ingest is the heartbeat afterwards) |
| `/api/v2/agents/unregister` | POST | unregister |
| `/api/v2/projects` | GET/POST | list projects / create one (POST with `name`) |
