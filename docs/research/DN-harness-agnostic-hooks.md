# DN — Harness-agnostic hooks for the Model B ecosystem

> **Frozen as history, 2026-12-19.** Model B's purpose, goals and rules are in [`docs/architecture.md`](../architecture.md), and its words in [`docs/dictionary.md`](../dictionary.md). This document takes no further amendments; a new ruling is dated in the architecture document's History, and a new design gets a design note.

**Author:** Antony (antonyj)
**Co-author:** vidushi-mdb (solo orchestrator — Model B)
**Date:** 2026-07-20
**Status:** DRAFT (survey complete; strategy recommended; implementation rides CR-MDB-013/015)
**Sources:** primary docs fetched 2026-07-20 — Claude Code (code.claude.com/docs/en/hooks), OpenAI Codex CLI (developers.openai.com/codex/hooks), Gemini CLI (geminicli.com/docs/hooks/), Cursor (cursor.com/docs/hooks), GitHub Copilot CLI (docs.github.com/en/copilot/reference/hooks-reference), opencode (opencode.ai/docs/plugins/), Sourcegraph Amp (ampcode.com/manual), agents.md, vercel-labs/skills.

## 1 Problem
PRD §D10.7 scopes hooks to the PROJECT (stack-specific concerns). The Model B ecosystem is harness-agnostic, but every harness implements hooks differently — and two (opencode, Amp) have no shell-hook contract at all (in-process TS plugins only). AGENTS.md and the Vercel skills standard define ZERO hook semantics, so hooks cannot ride either as a distribution vehicle. A portable design is required.

## 2 Survey summary (details in the fetched report)
- **Project-level config exists in every subprocess harness:** `.claude/settings.json` · `.codex/hooks.json` · `.gemini/settings.json` · `.cursor/hooks.json` · `.github/hooks/*.json`. opencode/Amp take project-dir TS plugins.
- **Universal event intersection (all 7):** pre-tool-use, post-tool-use, session-start, turn-stop. (+ prompt-submit, pre-compact across the 5 subprocess harnesses.)
- **Contract convergence:** stdin-JSON + exit-2-blocks is common to Claude/Codex/Gemini/Cursor/Copilot; Codex copies Claude's decision JSON verbatim; Copilot accepts Claude-style field casing natively.
- **Hard incompatibilities:** ask/defer decisions + input mutation are Claude-complete only; fail-direction diverges (Copilot preToolUse fail-closed, others fail-open); matcher regex anchored (Copilot) vs unanchored (Claude); Cursor matches shell command TEXT not tool name; timeout units s vs ms; Codex SHA-trust + Gemini fingerprints force human re-confirm on every regenerated config; cloud variants silently drop events.
- **Roster addendum (researched 2026-07-22, CR-MDB-015 §S4 step 0; primary docs: pi.dev/docs/latest/extensions · hermes-agent.nousresearch.com/docs/reference/cli-commands + /docs/user-guide/configuration):**
  - **pi (pi.dev / earendil-works):** FULL project-level support via TS extensions (`.pi/extensions/*.ts`, loaded after a project-TRUST prompt recorded in `~/.pi/agent/trust.json`). Events cover the universal set and more: `session_start`, `tool_call` (mutable input; return `{block:true, reason}` blocks), `tool_result`, `before_agent_start`, etc. Extensions spawn subprocesses via `pi.exec` — the DN §3(c) spawn-shim strategy applies directly (opencode-class emitter). Fail-closed IS honorable (shim blocks on spawn failure). Trust churn: the project-trust prompt is the re-confirm step (documented, accepted). **Event-map citations (VERIFY B2 follow-up, same primary doc):** the universal set maps to pi as `session-start`→`session_start`, `pre-tool-use`→`tool_call` (mutable input; `{block:true}`), `post-tool-use`→`tool_result`, `turn-stop`→`turn_end` (per-turn lifecycle events documented), `prompt-submit`→`input` ("when user sends input; can intercept or transform"). `pre-compact` has NO documented pi counterpart — DECLARED GAP: not emitted for pi, noted in the compiler report (same declared-degradation idiom as Hermes).
  - **Hermes (NousResearch hermes-agent):** shell-script hooks EXIST but are USER-SCOPE ONLY (`~/.hermes/config.yaml`; first-use consent allowlist `~/.hermes/shell-hooks-allowlist.json`; `hermes hooks list/test/doctor/revoke`); stdin-JSON payloads + per-hook timeout confirmed, but the BLOCKING contract (exit-code semantics) is under-documented and NO project-level hook declaration exists (project `./.hermes/plugins/` is a python plugin API behind an env opt-in, not shell hooks). v1 verdict: DECLARED DEGRADATION — the compiler emits an ADVISORY user-scope config snippet (manual adoption; consent allowlist forces human approval anyway) + a degradation report line; security-class fail-closed hooks are REFUSED for Hermes (blocking semantics unverifiable). Revisit when project-level declaration or a documented blocking contract ships.

## 3 Strategies considered
- **(a) Neutral schema → compiled per harness.** Scaffold emits each harness's native config (+ generated TS shim plugins for opencode/Amp). Gains native features + trust UX; costs N emitters + trust-reconfirm churn on regeneration.
- **(b) Least-common-denominator core.** Only the universal events, tool-name regex, allow/deny+reason. Fully portable, trivially testable; discards ask/mutation/subagent/file-watch richness.
- **(c) Shared script protocol + thin shims.** Hook LOGIC speaks the Claude contract (stdin JSON, exit 0/2, `hookSpecificOutput`) — near-zero shim for Claude/Codex/Copilot; field-name shims for Gemini/Cursor; spawn-wrappers for opencode/Amp. Logic written once, testable standalone; can't normalize fail-direction or timeout semantics.

## 4 Recommendation (design contract for CR-MDB-013/015)
**(a) + (c), with (b) as the guaranteed-portable core tier:**
1. A neutral hook-definition schema (event, matcher, command, decision-capability tier, timeout, fail-direction INTENT) lives in the project (scaffold-emitted, stack-derived).
2. Every `command` targets a **protocol-(c) script** (Claude-contract stdin/exit/JSON) from the shared script store — written once, unit-testable.
3. The scaffold/compiler emits per-harness native wiring; capabilities above the (b) core tier are emitted only where the harness supports them and DECLARED as degraded elsewhere (never silently lost).
4. Security-class hooks must state fail-direction intent; the compiler refuses to emit them to harnesses that cannot honor it (e.g. fail-closed impossible → emit refused + reported), because a guard that silently degrades is worse than none.
5. Trust-gate churn (Codex SHA, Gemini fingerprint) is accepted and documented as a re-confirm step in the scaffold's output.

## 5 Non-goals
- No attempt to standardize hooks INTO agents.md or the skills standard (out of our authority; revisit if those specs grow hook semantics).
- No normalization of harness-unique events (Claude FileChanged/Worktree*, Gemini BeforeModel, Cursor Tab hooks) — reachable via per-harness escape hatches in the schema, marked non-portable.
