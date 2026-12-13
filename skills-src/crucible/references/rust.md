# Crucible — Rust / Cargo stack (thin router)

**Authority:** the Model-B-owned bundled skill `crucible-report-rust`
(in the project's `.agents/skills/crucible-report-rust/`, rendered by `modelb-axi init` or `modelb-axi agents`) —
the full verb surface (`test --crate`, `regression-ingest`,
`workspace-regression`, `clippy`, gates — the pre-merge gate's first stage is
`stage: "lint"`, aborting with `lint-gate-abort`, skipped by `--skip-lint`
(`--skip-clippy` its alias)), endpoint routing, and report locations live
THERE. Every run streams through cargo-nextest 0.9.130 or later. Read it before
running anything.

Model B deltas only:

- Client: `~/.crucible/clients/rust-crucible.py` — Crucible's installed
  client, listed in `~/.crucible/crucible-clients.json`; a project runs the
  installed client (see the `crucible` skill).
- Agent naming: `CR-<ACRONYM>-NNN-<cycle id>-<ROLE>` for TDD-role agents;
  the project's `$WORKFLOW_ORCHESTRATOR` for orchestrators. Pass `--agent` explicitly.
- Tier verbs: `unit` runs the lib, bin and proc-macro tests and
  `integration` only the `tests/` targets; a declared `[profile.unit]` or
  `[profile.integration]` runs instead, and an explicit `--profile` against it
  is refused. `e2e` runs only with a declared tier (`tier-run-undeclared`
  without one) and takes no `--profile`. A selection that lists no test is
  refused (`tier-selection-empty`).
