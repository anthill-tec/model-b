# DN — Model B on four harnesses: Pi, Claude Code, Codex CLI and Antigravity CLI

> **Frozen as history, 2026-12-19.** Model B's purpose, goals and rules are in [`docs/architecture.md`](../architecture.md), and its words in [`docs/dictionary.md`](../dictionary.md). This document takes no further amendments; a new ruling is dated in the architecture document's History, and a new design gets a design note.

**Status:** RULED 2026-12-13 (§7.1); research recorded 2026-12-13 for DN-multi-harness-deploy-model §D31 (the user's ruling: four
harnesses, full workflow parity, project roots only, release 1.1.0 after CR-MDB-128). The open decisions in §7 are the
user's; the CRs in §8 are filed once they are ruled. Measured from published documentation only; §9 lists the live
probes required before any RED.

**Status:** research note, required by DN-multi-harness-deploy-model §D31 before any CR is filed. It is input to a DN amendment and a CR split. It decides nothing.
**Base:** Model B `develop` at `f7d0f78`. CR-MDB-128 (project-root-only deployment) is assumed merged first.
**Evidence retrieved:** 2026-12-13. Raw copies are in `/tmp/mdbh/{cc,cx,ag}-*.md`.
- Claude Code: `https://code.claude.com/docs/en/<page>.md` (sub-agents, hooks, settings, permissions, skills, mcp, memory, worktrees, headless, iam, common-workflows).
- Codex CLI: `https://developers.openai.com/codex/<page>` (hooks, subagents, skills, agents-md, config-basic/advanced/reference, rules, sandboxing, agent-approvals-security, mcp, noninteractive, cli-reference, cli-features).
- Antigravity: `https://antigravity.google/docs/<page>` (hooks, subagents, skills, rules, permissions, sandbox, mcp, settings, customization-discovery, plugins, cli/*). The latest CLI in `releases.json` is **1.5.16 (2026-11-24)**.

**Limits of the evidence:**
- `codex` and `agy` are not installed.
- `claude` is installed, but `claude --help` could not be run. lean-ctx's shell allowlist blocks the `claude` binary (`[BLOCKED — DO NOT RETRY]`, exit 126). Allowing it means running `lean-ctx allow claude`, which changes config, and this brief forbids that. Every Claude Code claim below therefore comes from the published docs, not from the installed binary's help.
- No harness session was run. Every "native" rating below comes from documentation only, and needs a live probe before a CR's RED.

---

## 1. Summary

- **Full parity is achievable for Claude Code.** It has project-scoped agents, hooks, permissions, skills, MCP and worktrees, and its hook protocol (stdin JSON, exit 2 blocks) is close to Model B's neutral protocol already.
- **Codex CLI reaches parity with three structural gaps:**
  - a sub-agent cannot set its own sandbox, approval policy or MCP servers;
  - a PreToolUse hook that errors **fails open**, which breaks `fail_direction = "closed"`;
  - project config, hooks and rules load only in a *trusted* project, and hooks additionally need per-hash trust.
- **Antigravity CLI is the newest and thinnest:**
  - a `.agents/` workspace layout (skills, agents, hooks, MCP);
  - a strong hook decision model;
  - **permissions live only in the user-scope `~/.gemini/antigravity-cli/settings.json`**, which conflicts with CR-MDB-128;
  - workspace trust is a user-scope list (`trustedWorkspaces`);
  - sub-agent tool restriction is weak (sub-agents inherit the parent's permissions).
- **The neutral layers survive unchanged:** skills (all four read `SKILL.md`), hook scripts and their stdin/exit protocol, the hook-instance TOML, `neutral_definition`, and `requirements.REQUIREMENTS` as the source of tool intents.
- **What must be rendered per harness:**
  - agent files;
  - hook wiring, plus a payload shim per harness;
  - the permission policy;
  - the MCP config;
  - the trust record;
  - the instruction-file name;
  - a per-harness tool-name vocabulary (the most pervasive change: skills, `AGENTS.md` and agent bodies name `ctx_*`, `modelb_worktree_enter`, `subagent` and similar tools).
- **The hardest parity items:**
  - the Sandesh wake watcher, which is a Pi extension today;
  - CR-MDB-039 worktree confinement, a Pi extension that stores `WF_WORKTREE_ROOT`;
  - the "lean-ctx `ctx_shell` is the only shell" rule.

  Each needs a per-harness mechanism, and on Codex and Antigravity some of these can only be approximated.

---

## 2. Model B's Pi surfaces today (the parity target)

| # | Surface | Pi mechanism today | Model B owner |
|---|---|---|---|
| S1 | Agent definitions | `.pi/agents/<stack>-<role>-agent.md`, YAML (`name`, `description`, `tools`, `thinking`, `permission:` map), sha256 marker | `agents.py` `neutral_definition` → `EMITTERS["pi"]=_emit_pi`, `PI_TOOL_NAMES` |
| S2 | Sub-agent dispatch | `@gotgenes/pi-subagents` (`subagent`, `get_subagent_result`, `steer_subagent`); `.pi/subagents.json` (maxConcurrent 4, turns, retention) | `requirements` row `dispatch`; skills cite `maxConcurrent` |
| S3 | Hooks | neutral TOML instance → `.pi/extensions/*.ts`, one shim per hook; neutral payload; `fail_direction=closed` honoured | `hooks.py`, `scaffold._hook_instances`, `hooks-src/` |
| S4 | Permission policy + shell gating | `.pi/extensions/pi-permission-system/config.json` (`"*":"ask"`, exact-name allows, `shellTools`, `commandEffects`, `external_directory_read`); `modelb-no-bash.ts` removes `bash` | `permission_policy.py` |
| S5 | Skills | `.pi/settings.json` lists skill paths; after CR-MDB-128, the project's `.agents/skills/` | `deploy`/`scaffold`, `generator/stack-skills.toml` |
| S6 | Extension/MCP tools | lean-ctx (`ctx_*`), sandesh-pi, `process`, web search, pi-lens, SoL-Pi (`edit`/`write`+`then_run`, `obs_recall`, `update_plan`) | `requirements.REQUIREMENTS`, `lean_ctx_config.py`, `.pi/sol-pi.json` |
| S7 | Worktree isolation | `modelb_worktree_enter/exit` (CR-MDB-039) + `block-write-outside-worktree` hook; dispatch routed into `.worktrees/<cr>` | worktree extension, `worktree-flow.py`, hook script |
| S8 | Project trust | Pi `trust.json` / `defaultProjectTrust` | `project_trust.py` |
| S9 | Project instruction file | `AGENTS.md` (+ `CLAUDE.md` symlink) | `scaffold._render_agents_md` |
| S10 | Bootstrap + wake watcher | sandesh-pi extension: `sandesh notify` watcher that wakes an idle session with a turn naming the unread ids; `/sandesh-watcher status` | `skills-src/bootstrap` |

---

## 3. Harness capability matrix

Ratings: **N** = native (a documented first-class mechanism); **S** = shim (achievable with Model-B-rendered glue); **✗** = not possible as specified (an approximation is noted).

| # | Surface | Claude Code | Codex CLI | Antigravity CLI (1.5.16) |
|---|---|---|---|---|
| S1 | Agent defs, project scope | **N** `.claude/agents/<name>.md`, YAML: `name`, `description`, `tools`, `disallowedTools`, `model`, `permissionMode`, `maxTurns`, `skills`, `mcpServers`, `hooks`, `effort`, `isolation: worktree`; unknown keys ignored (cc-sub-agents) | **N** `.codex/agents/<name>.toml`: `name`, `description`, `developer_instructions`, `model`, `model_reasoning_effort`, `features.*`, `skills.config`. **Cannot set** `sandbox_mode`, `approval_policy`, `mcp_servers` (cx-subagents) | **N** `.agents/agents/<name>.md` or `<name>/agent.md`, YAML: `name`, `description`, `tools`, `model` (default `inherit`), `mainAgent`, `subagent` (ag-subagents) |
| S1a | Per-role tool deny (`ROLE_DENIED_TOOLS`) | **N** `tools`/`disallowedTools` | **S/✗** only `features.<x>=false` (e.g. `features.shell_tool`); no per-tool allowlist; MCP inherited | **S** `tools:` list; but "subagents inherit the parent's permissions and sandbox" |
| S1b | Thinking level | **N** `effort` | **N** `model_reasoning_effort` (`low…max/ultra`) | **S** CLI `--effort`; no frontmatter field documented → approximate via `model` variant |
| S1c | Model / Switchyard route (D15) | **N** `model:` + `ANTHROPIC_BASE_URL` | **N** `model` + `openai_base_url` / `[model_providers.*]` | **✗** custom models only via Gemini-API `customModelsConfig` (`gemini-api://<base_url>`), user scope; no OpenAI-compatible base URL |
| S2 | Dispatch tool | **N** `Agent` (Task) tool, background agents; concurrency built in | **N** `spawn_agent` (+ wait/close); `[agents] max_concurrent_threads_per_session`; spawns only when instructions ask | **N** `invoke_subagent`, `define_subagent`; depth ≤10 |
| S2a | Steer a running sub-agent / fetch later | **S** background agent + `SendMessage` (documented for agent teams); otherwise none | **S** `send_input`/wait (per cx-subagents tool list) | **✗** not documented |
| S3 | Hooks, project scope | **N** `.claude/settings.json` `hooks`; ~25 events; stdin JSON; exit 2 blocks; `${CLAUDE_PROJECT_DIR}` | **N** `.codex/hooks.json` or inline `[hooks]` in `.codex/config.toml`; **trusted project + per-hash hook trust** (`--dangerously-bypass-hook-trust`) | **N** `.agents/hooks.json`; events SessionStart, PreToolUse, PostToolUse, PreInvocation, PostInvocation, Stop |
| S3a | Event coverage for the 6 neutral events | all 6 (`SessionStart`, `PreToolUse`, `PostToolUse`, `Stop`, `UserPromptSubmit`, `PreCompact`) | all 6 (`SessionStart`, `PreToolUse`, `PostToolUse`, `Stop`, `UserPromptSubmit`, `PreCompact`) | 4 of 6: no `prompt-submit` (PreInvocation ≈), no `pre-compact` |
| S3b | `fail_direction=closed` | **S** a wrapper turns non-protocol outcomes into exit 2 (wrapper script, not the harness) | **S/✗** harness fails **open** on error/timeout/malformed output; a wrapper can enforce closed on script error, but **not on wrapper timeout or crash** | **S** same wrapper; harness failure semantics undocumented → treat as open |
| S3c | Hooks fire in sub-agents | **N** (`agent_id`/`agent_type` in payload) | **N** (`SubagentStart/Stop`; tool hooks in sub-threads) | **unverified** |
| S4 | Permission policy, project scope | **N** `.claude/settings.json` `permissions.{allow,ask,deny}` + `defaultMode`; deny > ask > allow; rules like `Bash(cmd:*)`, `mcp__server__tool`, `Read(path)` | **N/S** sandbox (`workspace-write`) + `approval_policy` + Starlark `rules/*.rules` (`prefix_rule`) in `.codex/` (trusted only); MCP per-tool `default_tools_approval_mode` | **✗ at project scope**: allow/ask/deny live only in `~/.gemini/antigravity-cli/settings.json`; project-level substitute = PreToolUse hook returning `allow/ask/deny` |
| S4a | "lean-ctx `ctx_shell` is the only shell" | **S** `permissions.deny: ["Bash"]` + lean-ctx MCP | **S/✗** `features.shell_tool=false` removes shell; but then lean-ctx's MCP `ctx_shell` runs outside Codex's sandbox (sandbox governs only built-in exec) | **S/✗** PreToolUse hook denying `run_command`; `ctx_shell` via MCP runs unsandboxed |
| S4b | `commandEffects` / `shellTools` (reader vs writer classification of a shell command) | **S** `Bash(python3 *)`-style rules only; no reader/writer model | **S** `prefix_rule(decision=allow/prompt/forbidden)` | **✗** project scope; hook can emulate |
| S5 | Skills, project scope | **N** `.claude/skills/<n>/SKILL.md` (not `.agents/skills`) → render or symlink | **N** `.agents/skills/` (cwd up to repo root) | **N** `.agents/skills/` (parents up to repo root); body preload cap 24,000 bytes |
| S6 | MCP, project scope | **N** `.mcp.json` (project; approval prompt), `enabledMcpjsonServers` in settings | **N** `.codex/config.toml` `[mcp_servers.*]` (trusted) | **N** `.agents/mcp_config.json`; tools lazy by default, `tools.<t>.eager` |
| S6a | lean-ctx | **N** `lean-ctx init --agent claude [--project]` (writes MCP + hooks + rules) | **N** `lean-ctx init --agent codex` | **S** `--agent gemini` exists; Antigravity not listed in `lean-ctx init --help` |
| S6b | SoL-Pi (action fusion, obs packs, reducer, plan-compact) | **✗** Pi-only; drop or substitute | **✗** | **✗** |
| S6c | `process` (supervised background) | **S** native background Bash + `Monitor` | **S** native unified exec (background) | **✗/S** not documented |
| S6d | web search/fetch | **N** WebSearch/WebFetch | **N** `web_search` (hosted, not hookable) | **N** `read_url` |
| S6e | pi-lens code-intel | **✗** (LSP via plugins possible) | **✗** | **✗** |
| S7 | Worktree isolation | **N** `claude --worktree`, `EnterWorktree`, agent `isolation: worktree`; blocks Edit/Write + Bash cwd + git redirects into main checkout; worktrees under `.claude/worktrees/` | **S** `codex exec --worktree`, `/worktree`; sandbox `workspace-write` confines writes to cwd+roots; no "enter" tool | **S** sub-agent `workspace: branch` (auto worktree, auto-cleaned); no orchestrator "enter" tool |
| S7a | Model B layout `.worktrees/<cr>` (contract `worktree-layout.md`) | **S** keep `worktree-flow.py` + `block-write-outside-worktree` hook; native worktrees use another path | **S** same, + start the session with cwd = worktree | **S** same |
| S8 | Project trust | **N** `~/.claude.json` `projects[path].hasTrustDialogAccepted` (user-scope file) | **N** `~/.codex/config.toml` `[projects."<path>"] trust_level` (user-scope file) | **N** `settings.json` `trustedWorkspaces` (user-scope file) |
| S9 | Instruction file | `CLAUDE.md` (reads `AGENTS.md` only when no `CLAUDE.md`) → existing symlink works | `AGENTS.md` native; 32 KiB `project_doc_max_bytes` cap | `AGENTS.md`/`GEMINI.md` native; `.agents/rules/*.md` |
| S10 | Wake watcher | **S** `asyncRewake` hook: background command, exit 2 wakes an *idle* session, stderr shown to Claude; re-armed on wake | **✗** no wake mechanism documented → poll at turn boundaries (`Stop` hook) | **✗/S** `Stop` hook `decision:"continue"` keeps the session alive (busy loop risk; `continuationActive` guard) |
| H | Headless (for VERIFY/CI) | **N** `claude -p` | **N** `codex exec` | **N** `agy -p --output-format stream-json` |

---

## 4. Payload and protocol mapping (hooks)

The scripts stay as they are: neutral payload on stdin; exit 0 allows; exit 2 + `{"decision":"block","reason":…}` blocks (`hooks-src/schema.md`). Each harness gets one **generic stdlib Python shim**, `hooks-src/shims/<harness>`. It translates the harness payload to the neutral one, runs the script, and translates the answer back. This replaces one-TS-file-per-hook on non-Pi harnesses.

| Neutral key | Claude Code input | Codex input | Antigravity input |
|---|---|---|---|
| `tool_name` (via table) | `tool_name`: `Bash`→bash; `Write`→write; `Edit`/`MultiEdit`/`NotebookEdit`→edit; `Read`,`Grep`,`Glob`,`LS`→read/grep/find/ls; `mcp__lean-ctx__ctx_shell`→bash | `tool_name`: `Bash` (shell/exec_command)→bash; `apply_patch`→edit/write (paths parsed from patch body); `mcp__…` | `toolCall.name`: `run_command`→bash; `write_file`→write; `edit_file`→edit; `read_file`→read; `call_mcp_tool`→inspect args for server/tool |
| `tool_input` | `tool_input.command` / `.file_path` | `tool_input.command`; patch text | `toolCall.args` |
| `cwd` | `cwd` (follows into worktree) | `cwd` | `cwd` |
| `session_id` | `session_id` | `session_id`/`turn_id` | `conversationId` |
| block answer | exit 2 + stderr, or `hookSpecificOutput.permissionDecision:"deny"` | `permissionDecision:"deny"` or exit 2 + stderr | stdout `{"decision":"deny","reason":…}` |

Consequences:
- `apply_patch` (Codex) carries multiple paths. The shim must parse `*** Update File:` / `*** Add File:` lines into `paths`, as the Pi table already does for `ctx_patch`.
- MCP tool names differ per harness: `mcp__lean-ctx__ctx_shell` (Claude/Codex) and `call_mcp_tool` + args (Antigravity). The neutral mapping table in `schema.md` gains one sub-table per harness ("the one place to extend").
- The Claude Code shim must anchor script paths with `${CLAUDE_PROJECT_DIR}`. The `cwd` field follows worktrees; the project dir does not. This matches how `block-write-outside-worktree` reads `cwd`.

---

## 5. Proposed design

### 5.1 Neutral vs rendered

| Stays neutral (authored once) | Rendered per harness |
|---|---|
| `skills-src/*`, `generator/skills/*` (SKILL.md is standard on all four) | skill *location*: `.agents/skills/` (Codex, Antigravity, Pi after 128); `.claude/skills/` (Claude: symlinks or copies) |
| `hooks-src/scripts/*`, neutral payload, protocol | `hooks-src/shims/<harness>` (stdlib Python) + wiring file (`.pi/extensions/*.ts`, `.claude/settings.json#hooks`, `.codex/hooks.json`, `.agents/hooks.json`) |
| hook instance TOML (`_hook_instances`) | `fail_direction` realisation (wrapper; documented weakness on Codex) |
| `neutral_definition` (name, description, body, tool intents, thinking, skills, deny, model) | `EMITTERS[h]` + `<H>_TOOL_NAMES` intent maps; file format (MD/YAML vs TOML) |
| `requirements.REQUIREMENTS` (tool-intent rows) | rows gain a `harnesses` dimension: provider per harness (pi package / MCP server / native / unavailable) |
| permission *intent* (allow set, ask set, shell = ctx_shell only, readers) | `permission_policy.render_<h>()`: pi-permission-system JSON; `.claude/settings.json#permissions`; `.codex/config.toml` + `.codex/rules/modelb.rules`; Antigravity: a `permission-gate` PreToolUse hook (no project file exists) |
| MCP server list (lean-ctx, Sandesh MCP if any) | `.mcp.json`; `.codex/config.toml [mcp_servers]`; `.agents/mcp_config.json` |
| `AGENTS.md` content | file name/links: `CLAUDE.md` symlink (exists); Codex/Antigravity read `AGENTS.md` natively |
| **tool vocabulary in prose** | a `{{tool.<intent>}}` substitution in `AGENTS.md` / agent bodies / skills, or a harness-neutral phrasing pass (see D-OPEN-4) |

### 5.2 Code changes

- **`harness.py`:** `HARNESS_ROSTER` gains `("claude-code","claude")`, `("codex","codex")` and `("antigravity","agy")`. `detect_harnesses` uses `shutil.which` unchanged. The `.env` key `HARNESSES` (or the recorded harness set) drives `init`, `agents` and `migrate`.
- **`agents.py`:** adds `_emit_claude`, `_emit_codex` and `_emit_antigravity`, plus `CLAUDE_TOOL_NAMES`, `CODEX_FEATURES` and `AGY_TOOL_NAMES`. The existing "unknown intent dropped with reason" path reports the gaps per harness: on Codex, a role's `deny` that cannot be expressed becomes a recorded degradation, never a silent one.
- **`hooks.py`:** `compile_wiring(instances, harness)` dispatches to `_render_pi`, `_render_claude`, `_render_codex` and `_render_antigravity`. `_validate_wiring` is per harness. A neutral event the harness lacks (Antigravity `pre-compact`) raises a typed refusal or a recorded skip; this needs a decision (D-OPEN-6).
- **`permission_policy.py`:** gets one renderer per harness, all from the same intent set. Antigravity gets a new hook script, `hooks-src/scripts/permission-gate` (stdlib). It reads a rendered `.agents/modelb-permissions.json` and answers `allow`/`ask`/`deny`. Its rendered JSON is the only project-scope substitute.
- **`project_trust.py`:** per-harness trust writers. All three write **user-scope** files (see conflicts).
- **`requirements.py`:** every row gains `providers: {harness: …}`, and `preflight` probes per harness.
- **`scaffold.run_migrate`:** re-renders for every recorded harness. Removing a harness removes its marked files (sha256-marked, as today).
- **Generated `.gitignore` block:** extended with `.claude/settings.local.json`, `.codex/`, and the Model-B-marked `.agents/hooks.json` and `.agents/mcp_config.json` (machine-specific, like `.pi/`).

---

## 6. Conflicts with Model B rules (must be ruled on)

| # | Conflict | Where | Options |
|---|---|---|---|
| C1 | **Project-root-only (CR-MDB-128) vs user-scope trust.** All three trust records are user-scope files: `~/.claude.json`, `~/.codex/config.toml`, `~/.gemini/antigravity-cli/settings.json`. Codex loads *no* project config, hooks or rules untrusted; Antigravity's `trustedWorkspaces` is user-scope. | S8 | (a) Model B never writes trust; it prints the one command or step per harness and `release-check`/`preflight` verifies it (recommended; matches "delegate super-user ops"). (b) A narrow, backed-up, single-key write exception. |
| C2 | **Antigravity permissions exist only at user scope.** | S4 | (a) project-scope `permission-gate` hook (recommended); (b) accept user-scope rules (violates 128); (c) parity downgrade. |
| C3 | **"`ctx_shell` is the only shell"** cannot stay sandboxed on Codex and Antigravity. Removing the native shell (`features.shell_tool=false` / denying `run_command`) moves every command into lean-ctx's MCP process, which runs **outside the harness sandbox**. Keeping the native shell breaks the rule. | S4a | (a) per-harness rule: on Codex and Antigravity the native shell is the shell, and lean-ctx serves reads only (`lean-ctx init --mode hybrid`); (b) keep ctx_shell-only and accept the unsandboxed shell; (c) keep both, with hooks gating both. Claude Code can keep the rule (`deny: ["Bash"]`). |
| C4 | **`fail_direction="closed"` on Codex.** The harness fails open on hook error, timeout or malformed output. A wrapper fixes script errors but not a wrapper timeout or crash. | S3b | Accept and document as a known limit in `schema.md` (recommended), or refuse to compile closed hooks for Codex (loses the guards). |
| C5 | **Stdlib-only installer.** Every rendered artifact is JSON, TOML (hand-rolled writer exists), Markdown or Starlark text, so there is **no conflict**. lean-ctx's own `init --agent` must **not** be shelled out to for config writes that 128 forbids at user scope: it writes `~/.claude.json` / `~/.codex` unless run with `--project`. Model B renders lean-ctx's MCP entry itself. | S6a | Model B renders the MCP entries; it never calls `lean-ctx init`. |
| C6 | **Codex hooks need per-hash trust.** Every re-render (version bump, `migrate`) changes a hash and re-prompts. | S3 | Document; keep shims stable so wiring hashes change rarely (one generic shim, script name as argument). |
| C7 | **SoL-Pi is a declared prerequisite (DN §D28)** of every Model B project on Pi. It has no equivalent elsewhere, and `AGENTS.md` names `then_run`, `obs_recall` and `update_plan`. | S6b | Scope D28 to Pi; render the SoL-Pi section of `AGENTS.md` only for Pi. |
| C8 | **The Max subscription and Switchyard (D14/D15).** A Max subscription on Claude Code is first-party, and the D15 "extra usage" warning disappears. Routing Claude Code through Switchyard (`ANTHROPIC_BASE_URL`) needs an Anthropic-format endpoint, which Switchyard v0.2.0 may not serve. Antigravity cannot use Switchyard at all. | S1c | Rule per harness whether `model:` carries a route id or a native model. |
| C9 | **The 24,000-byte skill-body preload cap (Antigravity) and the 32 KiB `AGENTS.md` cap (Codex).** `AGENTS.md` is 34,832 bytes, **over Codex's default cap** (the excess is silently truncated). `bootstrap` (27,977), `crucible` (27,319), `git-workflow` (25,229) and `shutdown` (21,741) are near or over Antigravity's preload cap. Agent bodies are ~30 KB. | S5/S9 | (a) render `project_doc_max_bytes` in `.codex/config.toml`; (b) split skills by progressive disclosure into `references/`. |

---

## 7. Open decisions for the user

1. **D-OPEN-1 Trust (C1).** Model B prints or verifies trust per harness, or writes it under an exception.
2. **D-OPEN-2 Antigravity permissions (C2).** A hook gate at project scope, or user-scope rules.
3. **D-OPEN-3 Shell rule per harness (C3).**
4. **D-OPEN-4 Tool vocabulary in prose.** Skills, `AGENTS.md`, agent bodies and the `crucible-report-*` bundles name Pi/lean-ctx tools (`ctx_read`, `modelb_worktree_enter`, `subagent`, `maxConcurrent`). Options:
   - (a) render skills per harness from templates (`{{tool.read}}`). This breaks byte-faithful `crucible-report-*` imports and needs a Crucible CR.
   - (b) phrase skills harness-neutrally ("the harness's dispatch tool"), with a per-harness glossary rendered into `AGENTS.md`. **Recommended:** it keeps D18 ("skills stay neutral").
5. **D-OPEN-5 Worktree model.** Keep Model B's `.worktrees/<cr>` + `worktree-flow.py` + hook everywhere (recommended; one contract), or adopt each harness's native worktree. Orchestrator-side "enter":
   - Pi: the extension.
   - Claude: `EnterWorktree` (native, but under `.claude/worktrees/`, which breaks `worktree-layout.md`) or a `.worktrees` hook + cwd.
   - Codex and Antigravity: start a second session with cwd = worktree.
6. **D-OPEN-6 Missing events.** For a neutral event a harness lacks (Antigravity `prompt-submit`, `pre-compact`): skip with a recorded warning, or refuse.
7. **D-OPEN-7 Wake watcher.** Choose per harness:
   - Claude: an `asyncRewake` hook running `sandesh notify` (exit 2 on mail).
   - Codex: polling on `Stop` / `SessionStart`.
   - Antigravity: polling on `Stop`.

   Or accept "no wake; bootstrap polls" off Pi. A real wake on Codex and Antigravity needs upstream work.
8. **D-OPEN-8 Codex sub-agent sandbox inheritance.** A VERIFY or RED agent cannot get a narrower sandbox than its parent. Accept, or run role agents as separate `codex exec` processes with their own `--sandbox` (a dispatch shim; loses `spawn_agent`'s integration).
9. **D-OPEN-9 Model routing per harness (C8).**
10. **D-OPEN-10 Which harnesses are recorded.** One per project, or several side by side (all four write disjoint dirs; `AGENTS.md`, `.agents/skills` and `.agents/hooks.json` are shared by Codex and Antigravity, and Pi after 128 reads `.agents/skills` too).
11. **D-OPEN-11 Dropped Pi-only tools.** Confirm the parity definition excludes SoL-Pi, pi-lens and `process`, or name substitutes.

---

### 7.1 The user's rulings (2026-12-13)

| # | Decision | Ruling |
|---|---|---|
| R1 | Trust (C1) | Model B never writes a harness's trust record; `init` prints the step per harness, `preflight` and `release-check` verify it. **Amended 2026-12-18 (user):** Pi is excepted: its trust write (CR-MDB-095, `~/.pi/agent/trust.json`) stays, because SoL-Pi's per-project configuration loads only in a trusted project (DN-multi-harness-deploy-model §D28); it is the one user-scope write CR-MDB-128 keeps. |
| R2 | Antigravity permissions (C2) | A project-scope `permission-gate` hook enforces the policy; the user-scope rules file is untouched. |
| R3 | Shell rule (C3) | Per harness: Claude Code keeps `ctx_shell` as the only shell (`deny: ["Bash"]`); on Codex and Antigravity the harness's own sandboxed shell is the shell and lean-ctx serves reads only. |
| R4 | Tool vocabulary | Skills, references and agent bodies stay harness-neutral; `AGENTS.md` carries a glossary rendered per harness (§D18 kept; the `crucible-report-*` bundles stay byte-faithful). |
| R5 | Worktrees | One Model B model everywhere (`.worktrees/<cr>`, `worktree-flow.py`, the write-boundary hook); entering is per harness. |
| R6 | Missing hook events | Skipped with a recorded warning; the parity matrix lists them. |
| R7 | Wake watcher | A real wake on Claude Code (`asyncRewake` running `sandesh notify`); Codex and Antigravity check at session start and on `Stop`; an idle wake there is raised upstream. |
| R8 | Codex sub-agent sandbox | Accepted: a sub-agent inherits its parent's sandbox; a recorded limit. |
| R9 | Model routing | Native models off Pi; Switchyard route ids stay Pi-only for now. |
| R10 | Harnesses per project | Several side by side, recorded in `.env`; each is rendered. |
| R11 | Pi-only tools | Parity excludes SoL-Pi, pi-lens and the process tool; the SoL-Pi section renders only for Pi; §D28 is scoped to Pi. |
| R12 | Size caps (C9) | Codex's `project_doc_max_bytes` is rendered; the four large skills move detail into `references/` to stay under Antigravity's preload cap. |
| R13 | Codex fail-open (C4) | A wrapper catches script errors; the remaining gap is documented in `hooks-src/schema.md` and the parity matrix. |

C5 holds as the note says: Model B renders lean-ctx's MCP entries itself and never calls `lean-ctx init`. C6: hook-hash
re-approval on Codex is documented, and the shims stay stable so the hashes change rarely.

**Filed 2026-12-13 (user's ruling):** CR-MDB-129 to CR-MDB-138, the split below, as seeds in release 1.1.0 after
CR-MDB-128.

## 8. CR split (≤13 points each, after CR-MDB-128, target 1.1.0)

| Order | CR (proposed) | Scope | Pts | Depends on |
|---|---|---|---|---|
| 1 | **Harness roster + neutral seams** | `HARNESS_ROSTER` ×4; `requirements` `providers` per harness; `schema.md` per-harness mapping sub-tables; harness recorded in `.env`; preflight per harness; decisions D-OPEN-1/4/10 written into the DN | 8 | 128 |
| 2 | **Generic hook shim + Claude Code hooks** | `hooks-src/shims/claude-code` (stdlib); `_render_claude` → `.claude/settings.json#hooks`; closed-direction wrapper; tests | 8 | 1 |
| 3 | **Claude Code agents + permissions + skills + MCP** | `_emit_claude`, `CLAUDE_TOOL_NAMES`, `disallowedTools` from `deny`, `effort`; `render_claude` permissions (deny `Bash` when lean-ctx); `.claude/skills` links; `.mcp.json` lean-ctx entry; trust guidance | 13 | 2 |
| 4 | **Claude Code worktree + wake + bootstrap/shutdown parity** | worktree enter/exit per D-OPEN-5; `asyncRewake` Sandesh watcher hook; harness-neutral rephrase of bootstrap/shutdown/orchestration references (D-OPEN-4 b) | 13 | 3 |
| 5 | **Codex hooks** | `shims/codex` incl. `apply_patch` path parsing; `.codex/hooks.json`; hash-trust guidance; documented fail-open limit (C4) | 8 | 1 |
| 6 | **Codex agents + config + rules + MCP** | `_emit_codex` (TOML); `.codex/config.toml` (sandbox, approvals, `project_doc_max_bytes`, `[mcp_servers]`, `[agents]`); `rules/modelb.rules` from permission intents; C3 shell rule | 13 | 5 |
| 7 | **Codex worktree + wake/poll** | per D-OPEN-5/7/8 | 8 | 6 |
| 8 | **Antigravity hooks + permission-gate** | `shims/antigravity`; `.agents/hooks.json`; `permission-gate` script + rendered policy JSON (C2); missing-event policy | 13 | 1 |
| 9 | **Antigravity agents + MCP + rules + worktree/poll** | `_emit_antigravity`; `.agents/mcp_config.json` (eager lean-ctx core tools); `branch` workspace for TDD agents; skill-size split for the 24 KB preload cap | 13 | 8 |
| 10 | **`migrate` + `release-check` across harnesses; docs** | re-render/remove per recorded harness; install guide; DN §D31 closure; parity matrix test | 8 | 4, 7, 9 |

Total ≈ 105 points. Claude Code (CRs 2–4) is the cheapest and closest to parity and can ship first. Codex and Antigravity can then run in parallel tracks after CR 1.

---

## 9. Probes required before RED (documentation was not enough)

1. Claude Code, against the installed binary (needs `claude` on the lean-ctx allowlist, or the user running it):
   - `--help`;
   - does a project `.claude/settings.json` `permissions.deny: ["Bash"]` hold for sub-agents?
   - `asyncRewake` against a real `sandesh notify`.
2. Codex: does a project `.codex/hooks.json` load in a trusted project without an interactive hash prompt in `codex exec`? And what does the hook payload carry for `mcp__` tools?
3. Antigravity:
   - do workspace hooks fire inside sub-agents?
   - what happens when a hook times out (open or closed)?
   - does `.agents/hooks.json` load before `trustedWorkspaces` is set?
4. All three: does the lean-ctx MCP server, configured at project scope only, start without any user-scope `lean-ctx init`?
