# Crucible skills handover — provenance record

Six bundles in `skills-src/` came from Crucible on 2026-07-28 (Sandesh #1336, #1337; origin
`~/Documents/data_projects/crucible`, `clients/skills/`, commit `74018ea7af6dc55e0fc878eb87890e5097c58cf2`):
`crucible-register` and `crucible-report-{arduino,bun,java,python,rust}`. This is the only file under `skills-src/`
that names the origin.

- **Model B owns them:** their content, bundling and deploy. Crucible owns the clients they name.
- **They are reduced, not synced** (override O5 of `docs/research/DN-restructuring-plan.md`, user ruling
  2026-12-19; Crucible told in Sandesh #1900). Each says who runs which command and what the client's help does
  not, and points to the client's `--help` for the rest (rule of building 7). No doc-sync follows a Crucible
  release.
- **When a client's help is not enough** for an agent to use a verb right, Model B raises it with Crucible over
  Sandesh rather than writing around it.
- **Deploy:** `crucible-register` is deployed at user scope by the installer; `modelb-axi init` and
  `modelb-axi agents` render each `crucible-report-<stack>` into a project's `.agents/skills/` for the stacks it
  names.
- **Not imported:** the editor-overlay bundle (an IDE is not a stack) and `agent-protocol` (absorbed into the
  `crucible` skill).
