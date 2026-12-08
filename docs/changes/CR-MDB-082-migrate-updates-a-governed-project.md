# CR-MDB-082 — `migrate` brings a governed project up to the installed Model B

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-10-19 into release 1.0.0, wave 2).
Gap analysis, the spec and its pre-review happen in order when this CR starts.
**Type:** feature (CLI, scaffold, project registry, bootstrap)
**Priority:** P1 — release 1.0.0, wave 2.
**Depends on:** none known; the board is authoritative: read `queue`, not this line.
**Labels:** cli, migrate, scaffold, registry
**Design reference:** DN-scaffold-packaging §10, rulings 5 and 6 (2026-10-19); PRD D10.

## Context

A project Model B governs has no single way to catch up with a newer Model B. `modelb-axi agents`
re-renders the agent definitions and the permission policy, `modelb-axi release-workflow` the release
workflow, and nothing re-renders the hook wiring after `init`. A project does not record which Model B
version last rendered it, so nobody can tell it is behind.

## Scope (seed)

1. **`modelb-axi migrate` on a governed project** (its `.env` holds the registry): re-render every
   artifact Model B owns at the installed version — the agent definitions and permission policy, the
   hook wiring, the release workflow — under the ownership rules (a marked file is Model B's, a
   hand-modified one is skipped unless `--force-managed`, an unmarked one is never written), with
   `--dry-run`, `--force-managed` and `--modelb-home`; the project is the current directory, `--target`
   overrides it. It reports each file changed, skipped or left. The hook wiring is recomputed from
   `PROJECT_STACKS` and `ORCHESTRATION_MODE`, every hook stack and mode alike, including CR-MDB-100's
   `block-raw-git-flow` (user 2026-12-08, at CR-MDB-100's gap analysis: moved here from `agents`). A project Model B does not govern is
   refused, naming what `migrate` will do for it in a later release (CR-MDB-055).
2. **The rendered-by version.** A registry key recording the Model B version that last rendered the
   project: `init` and `migrate` write it; `migrate` reports the move from the recorded version to the
   installed one.
3. **`bootstrap` says when the installed Model B is newer** than the project's recorded version, and
   names `migrate`.
4. **The skills' older-project steps** that tell the orchestrator to run `agents` or edit by hand after
   an upgrade name `migrate`.
5. **The orchestration mode** (user 2026-11-08, PRD D6 amendment; the key is CR-MDB-100's): a project with
   no `ORCHESTRATION_MODE` gets one, inferred from its orchestrator key's prefix (`WORKFLOW_ORCHESTRATOR`, or
   `ORCHESTRATOR_LABEL` before item 7's rename; `vidushi-` solo,
   `Mainline-` multi) and its compiled hooks, confirmed with the user on an interactive run; under `--yes`
   the inference is written and reported.
6. **The scaffolded sections and `crucible.toml`'s generated comment** (user 2026-12-07, at CR-MDB-117's
   spec pre-review, P3). `migrate` also refreshes the AGENTS.md sections `init` renders: the Setup section and
   the capability contract. It refreshes the generated comment of the project's `crucible.toml` too, keeping
   the project's own tables. So a project scaffolded before CR-MDB-117 loses its xmlrunner route and toolchain
   line, and its default-board comment. Per PRD D6 (2026-12-07), a project migrates per release, in one go.
   **Widened** (user 2026-12-07, at CR-MDB-120's spec pre-review, P8):
   - `migrate` renders the per-project skill bundles CR-MDB-120 declares (`crucible-report-<stack>`, and
     `code-health` for rust) into `.agents/skills/`;
   - it refreshes the `AGENTS.md` skill freeze so the freeze names them.

   This is the path by which a project scaffolded before CR-MDB-120 regains the report bundles the 1.0.0
   installer removes from the user scope.
7. **The orchestrator key** (user 2026-12-07, at CR-MDB-118's gap analysis). `migrate` renames
   `ORCHESTRATOR_LABEL` to `WORKFLOW_ORCHESTRATOR` in the project's `.env` (root and sub-projects), keeping the
   value, and re-mirrors the board's project metadata (`project-meta --set` of the new key, `--unset` of the
   old). Until it has run, `bootstrap` stops, naming the fix.

## To measure at gap analysis

- Every artifact `init` renders that carries an ownership marker, and which already has a re-render
  path (`agents.render_project`, `hooks.compile_wiring`, the release-workflow renderer).
- The registry key's name and schema row (`project_schema.toml`, the `NOT_REGISTRY_KEYS` and
  stale-name gates), and how a project with no recorded version is treated.
- The flags `migrate` shares with `init` and `agents`, and the `--target` alignment of DN-scaffold-packaging
  §10 ruling 4 that this CR can already deliver for the verbs it touches.
- The re-score.
