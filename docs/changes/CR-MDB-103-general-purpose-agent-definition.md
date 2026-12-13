# CR-MDB-103 — A general-purpose agent definition with the approved tools

**Status:** COMPLETED (plan 275, cycles 363–366; VERIFY 365 found F1–F2, both fixed by the user's ruling in FIX
cycle 366; pre-merge gate 4936 tests, 12,335 results, 0 failed, 1 pending; empty `HOME` 4936 tests, 12 skips, the
home left empty; clean runner 4875 tests, 0 failed, 26 skips; coverage 6520/7054, 92.4%, no drop; merge approved by
the user 2026-12-08). Filed 2026-11-10 as a seed by the user's rulings, relayed as Crucible #1572. The spec was
written 2026-12-08 from the gap analysis and the user's two rulings there. The pre-review's findings P1–P15 were
folded the same day, with three further rulings (3–5 below).
Pre-review: ran — it supersedes a ruling, changes the lean-ctx contract, and the gap analysis needed the user's
rulings.
**Type:** feature (an agent definition)
**Priority:** P1 — release 1.0.0, wave 2 (board-authoritative: read `queue`).
**Points:** 8 (5 filed; user, 2026-12-08, at the pre-review).
**Depends on:** none on the board.
**Labels:** agents, generator, scaffold, lean-ctx
**Design reference:** PRD D10 item 8, with the 2026-11-10 and 2026-12-08 rulings beneath it;
DN-multi-harness-deploy-model §D17 (discovery order); CR-MDB-045 §S8 (the built-in form); CR-MDB-092 (the
out-of-scope item this supersedes); PRD D6 2026-12-07 (target projects hear of a change per release);
`contracts/lean-ctx.md` § Sub-agents.

## Context

pi-subagents' built-in `general-purpose` type has no agent file and declares no tools. Measured on pi-subagents
26.0.2:

- `default-agents.ts` omits `toolNames`, so `getToolNamesForType` returns the built-ins
  `read bash edit write grep find ls`.
- `loadCustomAgents` reads `<cwd>/.pi/agents/*.md` over `$PI_CODING_AGENT_DIR/agents/*.md`, keyed by file name.
  A project's `general-purpose.md` therefore overrides the built-in type, and its `tools:` is the allowlist.
- An unknown `subagent_type` falls back to `general-purpose` (`resolveAgentConfig`), so the override also
  governs a mistyped type.
- Pi ignores a listed tool whose extension is not loaded (`setActiveToolsByName`). The child-side `ask_parent`
  and `notify_parent` are added by pi-subagents itself.
- pi-permission-system reads a per-agent `permission:` from `.pi/agents/<name>.md` at the highest precedence.
  Tools missing from it fall back to the project policy.

The permission policy denies raw `bash` when lean-ctx is present. A `general-purpose` child therefore falls back
to the built-in `read`, `grep` and `find`, with no `ctx_*`, SoL-Pi or pi-lens tool. Crucible's research and
drafting agents hit this on 2026-11-10.

CR-MDB-092 kept the override out of scope (2026-10-29). The user ruled on 2026-11-10 to ship it.

### The user's rulings (2026-12-08)

At the gap analysis:

1. **In the built-in form** (an install that did not record lean-ctx present), the definition takes the phase
   agents' built-in form:
   - `bash` replaces `ctx_shell`;
   - no lean-ctx tool remains.

   That is the only form whose policy allows `bash`. "Never raw `bash`" holds wherever lean-ctx is present.
2. **The tools follow the install's recorded verdicts.** A recommended capability recorded absent leaves its
   tools out of `tools:` and `permission:`. The installer records the verdicts. After an extension is installed,
   the installer runs again, then the re-render adds the tools.

At the pre-review:

3. **Model B's own `.pi/agents/general-purpose.md` is tracked,** beside the four python copies. It is kept
   byte-identical to the render, and CR-MDB-094 later untracks them all together (P5).
4. **Only a verdict recorded absent drops a capability's tools.** An unknown verdict (an older `install.toml`
   with no row for it) keeps them; listing them is harmless (P6).
5. **8 points.**

## Scope

### §S1 — The definition

1. **A template, `generator/templates/general-purpose.tmpl`.**
   - Its name sits outside the role pattern `*.md.tmpl`, so the tests that treat that pattern as the list of
     roles, and every `neutral_definition(stack, role)` caller, do not see it. It still ships, since `pyproject`
     force-includes `generator/`.
   - It is stack-independent, with no stack substitutions.
   - **Its frontmatter** is emitted by the Pi emitter (`_emit_pi`): `name: general-purpose`, a `description`,
     `tools:`, and `permission:` with each listed tool `allow`.
   - It declares no `thinking:` and no `model:`, so the caller decides. **The emitter omits `thinking:` when the
     definition has none**, and treats absent `skills` as empty.
2. **`tools:` in the lean-ctx form** holds the following sets, each also `allow` under `permission:`, and each
   subject to §S1.4.
   - **lean-ctx:** every tool of the `lean-ctx` requirement row (`lean_ctx` and the `ctx_*` tools).
   - **SoL-Pi:** `update_plan` and `obs_recall` (`permission_policy.SOL_PI_TOOLS`).
   - **pi-lens:** the `code-intelligence` row's tools, less the policy's ask-set (`ASK_TOOLS`) and its
     situational tools (`ast_grep_search`, `ast_grep_outline`, `pi_lens_activate_tools`). That leaves
     `lens_diagnostics`, `symbol_search`, `module_report`, `read_symbol`, `read_enclosing`, `project_report` and
     `effective_config`.
   - **The built-ins:** `read`, `write`, `edit`, `grep`, `find` and `ls`.
   - **The `web-search` row's tools,** the `processes` row's, and `todo`.
   - **Never** raw `bash` in this form, and no `ask_user_question`.

   The rows are read from `modelb_axi.requirements` at render time and never restated.
3. **How the names reach the emitter.** `PI_TOOL_NAMES` drops any name it lacks (`translate_tools`). It gains an
   identity entry for each name §S1.2 lists, derived from the requirement rows and the fixed tuples rather than
   typed out. The phase agents' `tools:` are unchanged, since their stack files list their own intents.
4. **The built-in form** (ruling 1), selected by the lean-ctx verdict as for the phase agents:
   - `bash` takes `ctx_shell`'s place;
   - every tool of the `lean-ctx` row leaves `tools:` and `permission:`, `lean_ctx` included. `builtin_form`'s
     test for a lean-ctx tool covers the row, not only the `ctx_` prefix;
   - the body's lean-ctx passages are replaced from new `builtin-tools.toml` passages written for this
     definition;
   - a rendered text that still names lean-ctx is an `AgentRenderError`, as today.
5. **The verdicts** (rulings 2 and 4). A capability whose verdict is recorded absent leaves all its tools out of
   `tools:` and `permission:`: `code-intelligence`, `web-search` and `processes`.
   - An unknown verdict keeps them.
   - SoL-Pi's two tools and `todo` have no requirement row, so they are always listed.
6. **Its body states:**
   - Inside the project, use the `ctx_*` tools: `ctx_read` with `lines:N-M`, and `ctx_grep`, `ctx_find` and
     `ctx_ls`. Never `sed`, `cat`, `head`, `tail`, `grep` or `ls` through `ctx_shell`.
   - Outside the project, use the built-in read tools, as the phase agents' "Reading outside the repository"
     passage says.
   - Every AXI or board envelope is read whole: one verb per call, never piped or filtered. A long run redirects
     both its streams to a file under `/tmp`, and the envelope is read from that file with `read`.
   - Use `update_plan` for multi-step work, and `obs_recall` for a large result.
   - Long runs go through `process` when the definition lists it, and otherwise through the shell with a long
     timeout and output redirected to a file. The same rule applies to any other tool the verdicts can remove:
     the body never depends on a tool it may not have.
   - Never launch a GUI application from the shell, not even with `--help`.
   - The caller's brief binds: its write boundaries, and no board contact unless the brief says so.
   - In the built-in form, the passages say the same with the built-in tools.

### §S2 — Where it is rendered

1. **A separate render function**, `agents.render_general_purpose(harness, templates_dir, *, lean_ctx, tools)`,
   returns the definition's text.
   - `render_definitions` (the phase agents) is unchanged in what it returns.
   - Its callers add the general-purpose file to their maps.
   - A render failure (a missing or unreadable template or passages file, a built-in form still naming lean-ctx)
     raises `AgentRenderError`, so `init` and `agents` refuse before the first write, as for the phase agents.
2. **`init` and `agents` place it.**
   - `_prerender_agents` passes the recorded verdict map (`read_tool_verdicts`) and adds
     `.pi/agents/general-purpose.md` to the rendered texts.
   - `render_project` writes it under the same ownership rules (`place_owned`):
     - an intact copy is rewritten;
     - a hand-modified copy is skipped unless `--force-managed`;
     - an unmarked file a project made itself is never written, and is reported with a warning.
   - There is one file per project, whatever its stacks, including a project with no renderable stack.
3. **The installer deploys no agent definitions** (PRD D10 item 8). Nothing changes there.
4. **`generator/build.py`** renders `generator/agents/general-purpose.md`. It uses the lean-ctx form with every
   capability present, beside the 20 phase definitions.
   - `--check` covers it.
   - A `--stacks` or `--roles` filter leaves it out, unless no filter is given.
   - The docstring's count follows.
5. **Model B's own `.pi/agents/general-purpose.md`** (ruling 3) is committed, byte-identical to a fresh render.
   GREEN copies it; it never runs `modelb-axi agents` on the repository.

### §S3 — The texts that state the gap

1. **`contracts/lean-ctx.md` § Sub-agents.**
   - "Model B ships no such override" becomes the shipped definition, its tools, and its two forms.
   - The verdict rule is added.
   - Add that an unknown `subagent_type` falls back to it.
   - The pi-subagents facts stay.
2. **The scaffolded `AGENTS.md` lean-ctx section** (`scaffold.py`'s reach-tools line) says that a
   `general-purpose` dispatch gets the tools of the project's `general-purpose.md`.
3. **Model B's own `AGENTS.md`:**
   - the reach-tools line, to match;
   - the `generator/` row's count of rendered files, from 20 to 21.

### §S4 — Tests (PRD D6 2026-12-06: tests test features, never guard)

1. **Behaviour tests,** each driving `render_general_purpose`, `render_project`, or an `init`/`agents` run on a
   temporary project:
   - **lean-ctx form:** every approved tool is in `tools:` and is `allow` under `permission:`. There is no `bash`,
     no `ask_user_question`, no `thinking:` and no `model:`.
   - **Built-in form:** it has `bash`, no tool of the `lean-ctx` row (`lean_ctx` included), and a body that names
     no lean-ctx. This holds with a capability recorded absent too.
   - **Verdicts:** a capability recorded absent leaves its tools out of both lists; an unknown verdict keeps them.
   - **Placement:** `init` places the file once for a two-stack project, and once for a project with no
     renderable stack.
   - **Ownership:**
     - `agents` skips a hand-modified copy, and `--force-managed` rewrites it;
     - an unmarked hand-made `general-purpose.md` is never written and is reported;
     - a missing template refuses the run before any write.
2. **Prose pins.** The pins on the texts §S3 changes are removed, not rewritten, each with a
   `# MIGRATED at CR-MDB-103` note: `test_context_ledger_rule`, `test_project_tools_setup` and `test_contracts`.
3. **Tests over the rendered set** are scoped to the phase agents (`*-agent.md`), or loosened to presence and
   absence, each with its note. These checks assume every rendered definition is a phase agent:
   - `test_axi_envelope_read_whole`'s render count and its registration-line check;
   - `test_pi_agent_definitions`' stack × role count;
   - `test_agent_generator`'s listed and written counts;
   - `test_installer_assets`' exact set;
   - `test_harness_neutral_skills`' `RegenerationCleanTest`, which is met by ruling 3's tracked copy, not
     migrated;
   - `GeneratorRowCurrentTest`, which is met by §S3.3.
4. **No new test module,** unless `AGENTS.md`'s module count is updated in the same CR.

## Acceptance Criteria

- [ ] **AC1 (§S1, §S2).** Every §S4.1 behaviour test passes.
- [ ] **AC2 (§S2.4, §S2.5).** `generator/build.py --check` covers `generator/agents/general-purpose.md` and is
  clean. Model B's tracked `.pi/agents/general-purpose.md` equals a fresh sandboxed `agents` render.
- [ ] **AC3 (§S1.6, §S3, reviewed, not tested).**
  - The body carries §S1.6's rules in both forms, with a fallback wherever a tool can be absent.
  - The contract and both `AGENTS.md` texts say the override ships.
  - No shipped line names a CR id or an adopting project.
- [ ] **AC4 (§S4.2–§S4.4).**
  - The pins are removed or scoped with their notes.
  - No new module, or the count is updated.
  - The suite is green.

## Non-goals

- **Telling Crucible.** Seed item 5 asked for a notice at merge. Under PRD D6 2026-12-07, a project that consumes
  Model B hears of a change per release, so the notice goes in the 1.0.0 release notice to Crucible.
- **A dry-run listing.** `agents` has no `--dry-run`, and `init`'s file plan lists no agent definition today
  (P10). The seed's dry-run item is dropped.
- **`Explore` and `Plan`.** They keep pi-subagents' defaults.

## Measured at the gap analysis and the pre-review

- **Baseline:** 1828 tests, 4609 results, 0 failed, over the 40 modules that read the agent render, the
  scaffold's agents step, `.pi/agents`, the lean-ctx contract or `general-purpose`, plus `test_suite_hygiene`.
- **pi-subagents 26.0.2:** `default-agents.ts`, `agent-types.ts` and `custom-agents.ts`. The pre-review also read
  the session's tool activation and pi-permission-system's per-agent `permission:`.
- **The requirement rows' tools.**

  | Row | Tools | Policy |
  |---|---|---|
  | `lean-ctx` | 23 | `required` |
  | `code-intelligence` | 13, of which 7 are approved | `recommended` |
  | `web-search` | 2 | `recommended` |
  | `processes` | 1 | `recommended` |

- **The render path.** `_emit_pi` translates through `PI_TOOL_NAMES`, which lacks 24 of the approved names (P1).
  It always writes `thinking:` (P2). `builtin_form` drops only `ctx_`-prefixed names (P9).
- **The callers of `render_definitions`:** `_prerender_agents` (`init`, `agents`), `render_project`'s fallback,
  `build.py`, and five test sites. No installer or `migrate` path renders agents.
