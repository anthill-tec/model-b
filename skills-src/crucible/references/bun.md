# Crucible — Bun / TypeScript stack (thin router)

**Authority:** the Model-B-owned bundled skill `crucible-report-bun`
(in the project's `.agents/skills/crucible-report-bun/`, rendered by `modelb-axi init` or `modelb-axi agents`) —
the full verb surface (universal verbs + the plan verbs `plan-file`,
`cycle-activate`/`cycle-done`, `cr-close`), endpoint routing, and report
locations live THERE. `bun-crucible.py` is the REFERENCE IMPLEMENTATION for
the V2 client API. Read the bundle before running anything. A project declares
each script's record in its `crucible.targets` entry in `package.json`; the entry
marked `"test": true` is what `test` and `regression` run, else Bun's own test
runner.

Model B deltas only:

- Client: `~/.crucible/clients/bun-crucible.py` — Crucible's installed
  client, listed in `~/.crucible/crucible-clients.json`; a project runs the
  installed client (see the `crucible` skill).
- Agent naming: `CR-<ACRONYM>-NNN-<cycle id>-<ROLE>` for TDD-role agents;
  the project's `$WORKFLOW_ORCHESTRATOR` for orchestrators. Pass `--agent` explicitly.
