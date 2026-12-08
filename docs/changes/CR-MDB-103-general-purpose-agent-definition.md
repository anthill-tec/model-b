# CR-MDB-103 — A general-purpose agent definition with the approved tools

**Status:** PENDING. Filed 2026-11-10 as a seed by the user's rulings, relayed as Crucible #1572. The spec was
written 2026-12-08 from the gap analysis and the user's two rulings there (below).
Pre-review: due — it supersedes a ruling, changes the lean-ctx contract, and the gap analysis needed the user's
rulings.
**Type:** feature (an agent definition)
**Priority:** P1 — release 1.0.0, wave 2 (board-authoritative: read `queue`).
**Points:** 5.
**Depends on:** none on the board.
**Labels:** agents, generator, scaffold, lean-ctx
**Design reference:** PRD D10 item 8, and the 2026-11-10 ruling beneath it; DN-multi-harness-deploy-model §D17
(discovery order); CR-MDB-045 §S8 (the built-in form); CR-MDB-092 (the out-of-scope item this supersedes); PRD
D6 2026-12-07 (target projects hear of a change per release); `contracts/lean-ctx.md` § Sub-agents.

## Context

pi-subagents' built-in `general-purpose` type has no agent file and declares no tools. Measured on pi-subagents
26.0.2:

- `default-agents.ts` omits `toolNames`, so `getToolNamesForType` returns the built-ins
  `read bash edit write grep find ls`.
- `loadCustomAgents` reads `<cwd>/.pi/agents/*.md` over `$PI_CODING_AGENT_DIR/agents/*.md`, keyed by file name.
  A project's `general-purpose.md` therefore overrides the built-in type. Its frontmatter's `tools:` is the
  allowlist, and with no `tools:` key the agent gets the built-ins.

The permission policy denies raw `bash` when lean-ctx is present. A `general-purpose` child therefore falls back
to the built-in `read`, `grep` and `find`, with no `ctx_*`, SoL-Pi or pi-lens tool. Crucible's research and
drafting agents hit this on 2026-11-10 ("Bash denied … no ctx_* tools exposed").

CR-MDB-092 kept the override out of scope (2026-10-29). The user ruled on 2026-11-10 to ship it.

### The user's rulings at the gap analysis (2026-12-08)

1. **In the built-in form** (an install that did not record lean-ctx), the definition takes the phase agents'
   built-in form: `bash` in place of `ctx_shell`, and no `ctx_*` tool. That is also the only form in which the
   project's policy allows `bash`. "Never raw `bash`" holds wherever lean-ctx is present.
2. **The tools follow the install's recorded verdicts.** A recommended capability recorded absent (pi-lens's
   code intelligence, web search, processes) leaves its tools out of `tools:` and `permission:`. A re-render
   after the extension is installed adds them.

## Scope

### §S1 — The definition

1. **A template, `generator/templates/general-purpose.md.tmpl`,** stack-independent, with no stack substitutions.
   Its frontmatter is emitted by the Pi emitter, like the phase agents': `name: general-purpose`, a
   `description`, `tools:`, and `permission:` with each listed tool `allow`. It declares no `thinking:` and no
   `model:`, so the caller decides.
2. **`tools:` in the lean-ctx form** carries these tools, each also `allow` under `permission:`, and each subject
   to §S1.4:
   - **lean-ctx:** every tool of the `lean-ctx` requirement row (`lean_ctx` and the `ctx_*` tools). It is read
     from `modelb_axi.requirements` at render time, never restated.
   - **SoL-Pi:** `update_plan` and `obs_recall` (`permission_policy.SOL_PI_TOOLS`).
   - **pi-lens:** the read and diagnostic tools of the `code-intelligence` row:
     - `lens_diagnostics`, `symbol_search`, `module_report`, `read_symbol`, `read_enclosing`, `project_report`,
       `effective_config`;
     - never the row's write-capable tools, which are the policy's ask-set (`ast_grep_replace`, `lsp_navigation`,
       `lens_diagnostic_mark`);
     - not its situational tools (`ast_grep_search`, `ast_grep_outline`, `pi_lens_activate_tools`).
   - **The built-ins** `read`, `write`, `edit`, `grep`, `find`, `ls`, under the phase agents' "Reading outside the
     repository" passage.
   - **The `web-search` row's tools** (`web_search`, `web_fetch`), the `processes` row's (`process`), and `todo`.
   - **Never** raw `bash` in this form, and no user-interactive tool (`ask_user_question`), because the
     definition always runs as a sub-agent.
3. **The built-in form** (ruling 1), selected by the lean-ctx verdict as for the phase agents:
   - `bash` takes `ctx_shell`'s place;
   - every other lean-ctx tool leaves `tools:` and `permission:`;
   - the body's lean-ctx passages are replaced from `builtin-tools.toml`;
   - a rendered text that still names lean-ctx is an `AgentRenderError`, as today.
4. **The verdicts** (ruling 2). A capability whose recorded verdict is not present leaves all of its tools out of
   `tools:` and `permission:`: `code-intelligence`, `web-search` and `processes`. The verdicts are the same map
   `init` and `agents` already read (`read_tool_verdicts`). SoL-Pi's two tools and `todo` have no requirement
   row, so they are always listed.
5. **Its body states:**
   - Inside the project, use the `ctx_*` tools: `ctx_read` with `lines:N-M`, plus `ctx_grep`, `ctx_find` and
     `ctx_ls`. Never `sed`, `cat`, `head`, `tail`, `grep` or `ls` through `ctx_shell`.
   - Every AXI or board envelope is read whole: one verb per call, never piped or filtered. A long run's two
     streams are redirected to a file under `/tmp`, and the envelope is read from that file with `read`.
   - `update_plan` for multi-step work, and `obs_recall` for a large result.
   - Long runs go through `process`.
   - Never launch a GUI application from the shell, not even with `--help`.
   - The caller's brief binds: its write boundaries, and no board contact unless the brief says so.
   - **In the built-in form,** the passages say the same with the built-in tools.

### §S2 — Where it is rendered

1. **`agents.render_definitions` adds `general-purpose.md`** to each harness's project directory (Pi:
   `.pi/agents/general-purpose.md`). There is one per project, whatever its stacks, with the same ownership marker
   and placement rules (`place_owned`).
   - It takes the verdicts it needs for §S1.4.
   - `render_project` writes it, so `modelb-axi init` and `modelb-axi agents` both place it.
   - A hand-modified copy is skipped unless `--force-managed`, as for the phase agents.
2. **The installer deploys no agent definitions** (PRD D10 item 8). Nothing changes there.
3. **`generator/build.py` renders it as `generator/agents/general-purpose.md`.** This is the lean-ctx form with
   every capability present, beside the 20 phase definitions, so `--check` covers its drift.
4. **The dry-run file plan** of `init` and `agents` lists it.

### §S3 — The texts that state the gap

1. `contracts/lean-ctx.md` § Sub-agents: "Model B ships no such override" becomes the shipped definition, its
   tools and its two forms. The pi-subagents facts above stay.
2. The scaffolded `AGENTS.md` lean-ctx section (`scaffold.py`'s reach-tools line) says that a `general-purpose`
   dispatch gets the project's `general-purpose.md` tools.
3. Model B's own `AGENTS.md` reach-tools line, to match.

### §S4 — Tests (PRD D6 2026-12-06: tests test features, never guard)

1. **Behaviour tests**, each driving `render_definitions` or `render_project` on a temporary project:
   - **The lean-ctx form** has every approved tool in `tools:` and as `allow` under `permission:`, and has no
     `bash` and no `ask_user_question`.
   - **The built-in form** has `bash` and no `ctx_*`, and its body names no lean-ctx.
   - **A capability recorded absent** leaves its tools out of both lists.
   - **One file per project:**
     - its path is `.pi/agents/general-purpose.md` for a two-stack project;
     - an `init` run on a temporary project places it;
     - an `agents` re-render skips a hand-modified copy.
2. **The prose pins** on the texts §S3 changes are removed, not rewritten: `test_context_ledger_rule`,
   `test_project_tools_setup` and `test_contracts`, each with a `# MIGRATED at CR-MDB-103` note.
3. **A test over a count or an exact list of the rendered files** (for example, 20 definitions in
   `generator/agents/`) is loosened to presence and absence, with its note.
4. **No new test module,** unless `AGENTS.md`'s module count is updated in the same CR.

## Acceptance Criteria

- [ ] **AC1 (§S1, §S2).** The §S4.1 behaviour tests pass. Specifically:
  - `init` and `agents` place `.pi/agents/general-purpose.md` once per project;
  - in the lean-ctx form its `tools:` and `permission:` carry §S1.2's set, less any capability recorded absent,
    with no `bash` and no `ask_user_question`;
  - in the built-in form, `bash` replaces `ctx_shell` and no lean-ctx tool or text remains.
- [ ] **AC2 (§S2.3).** `generator/build.py --check` covers `generator/agents/general-purpose.md` and is clean.
- [ ] **AC3 (§S1.5, §S3, reviewed, not tested).** The body carries §S1.5's rules in both forms. The contract and
  both `AGENTS.md` lines say the override ships. No shipped line names a CR id or an adopting project.
- [ ] **AC4 (§S4).**
  - The prose pins are removed with their notes.
  - No new module (or the count is updated).
  - The suite is green.

## Non-goals

- **Telling Crucible.** Seed item 5 asked for a notice at merge. Under PRD D6 2026-12-07, a project that consumes
  Model B hears of a change per release, so the notice goes in the 1.0.0 release notice to Crucible.
- **Model B's own `.pi/agents/general-purpose.md`.** It is machine-rendered by `modelb-axi agents` and is not
  tracked; it arrives with the release migration. GREEN never runs `modelb-axi agents` on the repo.
- **`Explore` and `Plan`.** They keep pi-subagents' defaults.

## Measured at the gap analysis

- **Baseline:** the 40 modules reading the agent render, the scaffold's agents step, `.pi/agents`, the lean-ctx
  contract or `general-purpose`, plus `test_suite_hygiene`. 1828 tests, 4609 results, 0 failed.
- **pi-subagents 26.0.2:** `default-agents.ts`, `agent-types.ts` (`getToolNamesForType`, `BUILTIN_TOOL_NAMES`)
  and `custom-agents.ts` (`loadCustomAgents`, `listField(fm.tools, …)`).
- **The requirement rows' tools:**
  - `lean-ctx`: 23 tools, exactly the seed's lean-ctx list.
  - `code-intelligence`: 13 tools, of which 7 are the approved read and diagnostic tools.
  - `web-search`: `web_fetch`, `web_search`.
  - `processes`: `process`.

  `lean-ctx` is `required`; `code-intelligence`, `web-search` and `processes` are `recommended`.
- **The text pins** on the gap: `test_context_ledger_rule`, `test_project_tools_setup` and `test_contracts`. No
  skill under `skills-src/` names `general-purpose`.
