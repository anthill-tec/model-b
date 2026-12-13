<!-- The `arduino-stack` skill's orchestrator reference: the Arduino firmware mechanics an orchestrator owns (moved into the skill). -->

# Arduino Orchestration — firmware tiers + Crucible (orchestrator-side)

Arduino-stack embodiment of `orchestration-common.md` (workflow, approval gates,
dispatch, verify-independently — not restated here) and
`~/.agents/skills/model-b/references/sub-agent-procedure.md` (sub-agent procedure). This file is
the Arduino firmware mechanics an orchestrator owns: keeping the agents' toolset current. The
hardware-driver rules live in the arduino agent definitions' GREEN and FIX gotchas.

> CR / PRD / DN doc conventions → the `cr-authoring` skill (universal). Test runs and ingest go
> through `~/.crucible/clients/arduino-crucible.py` (the `crucible` skill, `references/arduino.md`).
> Electronics design (boards, schematics, EDA) is EXCLUDED from Model B — never here.

## Test tiers and agents
- **When an Arduino test tier or tool lands, raise it to Model B so its arduino stack definition is
  updated; update the project's own test-stack documents in the same change.** An agent definition must
  never describe a stale toolset.
- **`~/.crucible/clients/arduino-crucible.py`** — no project hardcoded: `--project-dir`/`$ARDUINO_CRUCIBLE_PROJECT_DIR`, else the cwd — the directory holding `.env` and `tests/native/`; reads `CRUCIBLE_PROJECT_KEY` (a UUID) from `<project-dir>/.env`. The project's root `.env`, loaded by direnv: `ARDUINO_FQBN` (the board's FQBN), `ARDUINO_CLI` (the `arduino-cli` command) and, when the firmware is a sub-project below the root, `ARDUINO_CRUCIBLE_PROJECT_DIR`. The client's own defaults fit no project in particular, so the project sets the first two.
- **The stream rule:** When `CRUCIBLE_STREAM` is set, the Makefile's test binaries write one `test-end` line per test to that file, written and flushed as the test ends, with no `run-start` or `run-end` line; when it is unset they write nothing; and a target is declared in `crucible.toml` only once its Makefile does this.
