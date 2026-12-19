# CR-MDB-131 — Claude Code: agent definitions, the permission policy, skills and MCP

**Status:** **VOID** 2026-12-19 (board `state: VOID`): overridden by the dispatcher (DN-restructuring-plan, user ruling
2026-12-19). It was a seed, never a finished spec (filed 2026-12-13 by the user's ruling: DN-multi-harness-deploy-model
§D31, DN-four-harnesses §7.1 R1–R13). Gap analysis and the spec happen in order when this CR starts, beginning with the
live probes DN-four-harnesses §9 lists for this harness.
**Type:** feature (harness support)
**Priority:** P1 — release 1.1.0, after CR-MDB-128 (board-authoritative: read `queue`).
**Depends on:** CR-MDB-130.
**Labels:** harness, multi-harness
**Points:** 13 (DN-four-harnesses §8's estimate; the gap analysis re-measures it).
**Design reference:** DN-four-harnesses (§3 capability matrix, §5 design, §7.1 rulings, §8 split, §9 probes);
DN-multi-harness-deploy-model §D17, §D18, §D31; CR-MDB-128.

## Scope (seed)

1. Agent definitions are rendered into `.claude/agents/` with Claude Code's tool names and permissions.
2. The project's permission policy is rendered into `.claude/settings.json`; with lean-ctx, `Bash` is denied, so `ctx_shell` is the only shell (R3).
3. The project's skills are reachable from `.claude/skills/`; lean-ctx's MCP entry is rendered into `.mcp.json` (never `lean-ctx init`).
