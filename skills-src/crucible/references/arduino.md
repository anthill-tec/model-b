# Crucible — Arduino / firmware stack (thin router)

**Authority:** the Model-B-owned bundled skill `crucible-report-arduino`
(`skills-src/crucible-report-arduino/`, deployed by the modelb-axi installer)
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
  `<agent-type>-<project>` for orchestrators. Pass `--agent` and
  `--project-dir` explicitly.
