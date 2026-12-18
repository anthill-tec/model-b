# CR-MDB-128 — Model B works from project roots only: nothing deployed at user scope

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-13 by the user's ruling during 1.0.1's
post-release maintenance: "ModelB is supposed to work with project roots only"). Gap analysis and the spec happen in
order when this CR starts; the user rules on its design there.
**Type:** feature (the installer, `init`, `agents`, `migrate` and the hook wiring)
**Priority:** P1 — release 1.1.0 (board-authoritative: read `queue`).
**Depends on:** none.
**Labels:** installer, project-scope, hooks
**Points:** 13 (orchestrator's filing estimate; the gap analysis re-measures it, and splits it if it scores more).
**Design reference:** PRD D6 (amended 2026-12-07: a small user-scope set ships; this CR revisits it); CR-MDB-120 (the
user-scope set); PRD D9/D10 (the installer as the only deployment channel).

## Context

1.0.1's installer, run with `--target-root ~`, deploys into `~/.agents`: nine shared skills (`model-b`, `bootstrap`,
`shutdown`, `crucible`, `crucible-register`, `cr-authoring`, `gap-analysis`, `git-workflow`, `chrome-ui-relay`), the hook
scripts (`~/.agents/hooks/scripts`), which every project's `.pi/extensions/*.ts` calls, and the tool scripts
(`~/.agents/scripts`). The user ruled that Model B works from project roots only.

## Scope (seed)

1. **The shared skills, the hook scripts and the tool scripts are rendered into each project** by `init`, `agents` and
   `migrate`, beside what is rendered there today.
2. **The project's hook wiring and every shipped text** name the project-local paths, never `~/.agents`.
3. **The installer deploys nothing at user scope:** it keeps its checks, its `install.toml` and its removal of what an
   earlier release deployed (backed up, as for the old agent definitions). Pi's trust write stays, the one exception
   (DN-four-harnesses R1, amended 2026-12-18).
4. **`migrate` moves an existing project over,** and the release notes carry the upgrading step.

## To measure at gap analysis

- Every consumer of a `~/.agents` path: hooks, skills, agent templates, scripts, contracts, tests.
- How the orchestrator's own skills (`bootstrap`, `model-b`) reach a session started in a project.
- Whether `install.toml` and `MODELB_HOME` still have a role.
