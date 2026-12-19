---
name: crucible
description: Who runs which Crucible client command, and when, in a Model B project — register, every test run, the plan and cycle verbs, the gate, unregister. The client's own --help is the reference for its flags. Use for every RED, GREEN, VERIFY, FIX and regression run, and for the board's plan and cycle verbs.
---

# Crucible

Crucible runs and records tests, and holds the board: the queue, plans, cycles, runs, milestones and releases, the
one record of the state of the work. Model B uses it for that and does not explain it: each verb's flags and
answers are in the client's `--help` and its envelope (rule of building 7).

## The client

- **One client per stack,** installed by Crucible's own installer and listed in `~/.crucible/crucible-clients.json`
  (the key is the stack name; quarkus and java share `mvn-crucible.py`). The usual path is
  `~/.crucible/clients/<stack>-crucible.py`. Model B ships none of them, and no project keeps a copy.
- **The client runs the tests and records the run in one call,** under the agent id it is given. A test runner is
  never invoked directly.
- **The project's `.env`** holds `CRUCIBLE_PROJECT_KEY`; its `crucible.toml` declares the board's URL, the suites
  and the gate's skipped steps.
- **Every call is an AXI command:** run uncompressed, its envelope read whole (`orchestration-common` § Every AXI
  envelope is read whole).
- **The stack's own facts** (its runner, its narrowest selection, its gaps) are in the project's
  `crucible-report-<stack>` skill.

## Who runs what, and when

| Who | When | Command |
|---|---|---|
| Every agent | first act | `register --agent <id> --role <ROLE>`, a TDD role adding `--cycle <id>`; a chore agent or AUDIT `--role report` |
| Every agent | last act | `unregister --agent <id>` |
| RED, GREEN, FIX | each run of the cycle's tests | the stack's targeted `test` (or tier verb), narrowed to its own tests, no coverage |
| VERIFY | its review | the feature's tests, narrowed the same way |
| Orchestrator | bootstrap and shutdown | `register --agent "$WORKFLOW_ORCHESTRATOR" --role ORCHESTRATOR`; `unregister` last |
| Orchestrator | the SCRUM | `cr-plan`, `cr-depends`, `wave-sequence`, `milestone --type gap-analysis --agent <id>`, `cr-void`, `cr-supersede` |
| Orchestrator | a change request's start | `plan-file`, each cycle with its kind |
| Orchestrator | each cycle | `cycle-activate`, then `cycle-done` once its runs are on the board; `cycle-add --kind fix` for a FIX cycle |
| Orchestrator | close-out | `pre-merge-gate --cycle <last cycle> --agent <id>`, then `cycle-done`; after the merge, `cr-close --commit <merge sha> --agent <id>` |
| Orchestrator | a wave's end | `gate-run --intent <goal> --agent <id>`, which runs no-mistakes with the steps `crucible.toml` skips |
| Orchestrator | a release | `release-propose`, the release's gate under `--release`, `milestone --type release --agent <id>` |

- **Every run keeps its agent live;** there is no ping loop.
- **An agent's run is recorded against its bound cycle.** A run outside any cycle (a chore, a baseline) carries the
  client's `no-cycle` warning, expected.
- **A run is ingested before its cycle's `cycle-done`.** A finished cycle refuses later runs; a FIX cycle's agent
  registers against the FIX cycle.
- **Coverage is measured only by a full, green run** (`regression --coverage`, the gate); a targeted or failing run
  measures none.
- **Telemetry comes from the board:** a run's counts, a coverage baseline (`run <event> --files all`), a release's
  record. No figure is kept by hand in a file.
- **The board is reached only through the client's verbs,** never its HTTP API or database. A refusal or HOLD is a
  stop, told to the user. When no verb does what is needed, tell the user and raise it with Crucible.
