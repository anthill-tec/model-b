# Crucible — Quarkus / Java stack (thin router)

**Authority:** the Model-B-owned bundled skill `crucible-report-java`
(in the project's `.agents/skills/crucible-report-java/`, rendered by `modelb-axi init` or `modelb-axi agents`) —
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
  the project's `$WORKFLOW_ORCHESTRATOR` for orchestrators. Pass `--agent` explicitly.
- Tier verbs: `unit` runs `clean test`; `module` runs `clean test -pl <m>`
  and needs `--module` or a declared `module` profile (`tier-run-undeclared`
  with neither); `integration` runs `clean verify` and files only failsafe's
  reports; `e2e` runs only a declared `e2e` profile (`tier-run-undeclared` with
  none). A `pom.xml` profile whose id is the tier takes the verb over, and a
  `--profile` that no `pom.xml` or `~/.m2/settings.xml` declares is refused.
