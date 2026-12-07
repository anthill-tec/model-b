# CR-MDB-120 — Project-scope generation: agents and skills rendered into the project, and the historical user scope cleaned out at release

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-07 by the user's ruling after CR-MDB-108's
merge; PRD D6 amended 2026-12-07, DN §D17 amended the same day). Gap analysis and the spec happen in order when
this CR starts. Pre-review: due (8 points; it changes what the installer writes and removes in the user's home,
and which skills a project carries).
**Type:** feature (installer, `init`, `agents`, generator)
**Priority:** P1 — release 1.0.0, wave 2, after CR-MDB-117 (board-authoritative: read `queue`).
**Depends on:** CR-MDB-117 (the installer and scaffold side of Crucible 0.4.0/0.5.0).
**Labels:** installer, scaffold, skills, generator, agents, release
**Points:** 8 (orchestrator's filing estimate; the gap analysis re-measures it for the user's ruling).
**Design reference:** PRD D6 (amended 2026-12-07); DN-multi-harness-deploy-model §D17 (amended 2026-12-07);
CR-MDB-085 (stack skills rendered per project); CR-MDB-040 (installer prune).

## Context

Model B is about the target project, not the user's global agent set. Apart from the orchestrator's definition
and a few skills every project shares, its agent definitions and skills are to be generated into the target
project, every time, filtered by the project's settings; only those few ship at user scope. Today the installer
deploys every `skills-src/` bundle to `~/.agents/skills/`, and `~/.pi/agent/agents/` still holds the 20 historical
stack × role definitions DN §D17 left in place (no manifest tracks them, so no prune removes them). The user scope
is production: the 1.0.0 release overwrites or removes the historical set.

## Scope (seed)

1. **The user-scope set:** which skills (and which orchestrator definition) every project shares and so ship at
   user scope; everything else is rendered per project.
2. **Per-project rendering:** `init` and `agents` render the remaining skills into the project, every time,
   filtered by its settings (stacks, project type), alongside the agent definitions they render today.
3. **The release-time cleanup:** the installer removes the historical Model B definitions from
   `~/.pi/agent/agents/` and the user-scope bundles that are now per project, safely (Model B's own files only,
   never `inbox-analyst.md` or another tool's; hand-modified files reported, not clobbered) and idempotently.
4. **Guards and docs:** the deploy and scaffold gates, the install guide, `AGENTS.md`.

## To measure at gap analysis

- Which bundles carry project or stack facts, and the proposed user-scope set, for the user's ruling.
- How a project's `AGENTS.md` selection (PRD D10.3) and CR-MDB-085's stack-skill rendering extend to the rest.
- How the installer recognises the historical definitions it did not deploy (no manifest entry).
- Model B's own sessions: `.pi/settings.json` naming `skills-src/` (PRD D6, 2026-12-07) against the rendered set.
- The behaviour units.
