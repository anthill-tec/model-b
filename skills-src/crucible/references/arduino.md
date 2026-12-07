# Crucible — Arduino / firmware stack (thin router)

**Authority:** the Model-B-owned bundled skill `crucible-report-arduino`
(in the project's `.agents/skills/crucible-report-arduino/`, rendered by `modelb-axi init` or `modelb-axi agents`)
— the full verb surface (`test`/`unit` (native host make junit),
`regression` (coverage under `--coverage`), `auto-ingest` (recovery only),
`check`/`compile` (arduino-cli), `lint`, gates with `pre-merge-gate --suites`,
the read verbs `runs`/`run` and `release-notes --release`),
endpoint routing, and report locations live THERE. Read it before running
anything.

Model B deltas only:

- Client: `~/.crucible/clients/arduino-crucible.py` — Crucible's installed
  client, listed in `~/.crucible/crucible-clients.json`; a project runs the
  installed client (see the `crucible` skill).
- Agent naming: `CR-<ACRONYM>-NNN-<cycle id>-<ROLE>` for TDD-role agents;
  the project's `$WORKFLOW_ORCHESTRATOR` for orchestrators. Pass `--agent` and
  `--project-dir` explicitly.
- Tier verbs: `unit` runs `tests/native`, `integration` runs `tests/sim` and
  `e2e` runs `tests/hil`; a declared `junit-<tier>` target runs instead. A tier
  with neither its directory nor a declared target answers
  `tier-run-undeclared`. A run whose reports hold no case, or only skipped
  ones (a `tests/hil` run with no board attached among them), is refused with
  `tier-selection-empty` and files nothing.
