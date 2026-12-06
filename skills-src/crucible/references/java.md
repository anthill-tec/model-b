# Crucible — Quarkus / Java stack (thin router)

**Authority:** the Model-B-owned bundled skill `crucible-report-java`
(`skills-src/crucible-report-java/`, deployed by the modelb-axi installer) —
the full verb surface (`unit --test`, `module`, `regression` with JaCoCo under
`--coverage`, `lint`, gates with `pre-merge-gate --suites`, the read verbs
`runs`/`run` and `release-notes --release`), endpoint routing, and report
locations live THERE. Read it before
running anything.

Model B deltas only:

- Client: `~/.crucible/clients/mvn-crucible.py` — Crucible's installed
  client, listed in `~/.crucible/crucible-clients.json`; a project runs the
  installed client (see the `crucible` skill).
- Agent naming: `CR-<ACRONYM>-NNN-<cycle id>-<ROLE>` for TDD-role agents;
  `<agent-type>-<project>` for orchestrators. Pass `--agent` explicitly.
