# CR-MDB-105 — The policy allows SoL-Pi's tools, codemode and Pi's own MCP tools, and the workflow reads outside the project with the built-in tools

**Status:** COMPLETED (plan 269, cycles 340–342; VERIFY passed with no findings; pre-merge gate 12,270
results, 0 failed, 1 pending; the orchestrator's live check, a fresh session on the re-rendered policy, asked
nothing; merged 2026-12-07 on the user's sign-off, which also approved filing the §S3 request). Spec drafted
2026-12-07 from the gap analysis (filed 2026-11-11 by the user's rulings,
DN-multi-harness-deploy-model §D27, the second 2026-11-11 ruling; widened 2026-11-27 by the user: reads outside
the project folder; amended 2026-12-07 by the user's rulings on the permission investigation, §D27: the reads
outside the project use the built-in tools, and this CR runs next, before CR-MDB-117). Pre-review: ran — the gap
analysis needed the user's rulings (2026-12-07), and the CR touches a contract (`contracts/lean-ctx.md`); it ran
2026-12-07 (`CR-MDB-105-SPEC-REVIEW`), and its findings P1–P8 were folded the same day, with the user's rulings on
P3 and P8.
**Type:** feature (the generated permission policy, the scaffolded `AGENTS.md`, the install guide)
**Priority:** P1 — release 1.0.0, wave 2, next (user 2026-12-07; board-authoritative: read `queue`).
**Depends on:** none on the board.
**Labels:** permission-policy, pi, sol-pi, mcp, codemode, lean-ctx
**Points:** 5 (filed 5; re-scored 5 at gap analysis 2026-12-07: two fixed tool tuples, the read map, one rule
sentence in three places, the install guide and its copy, and their guards).
**Design reference:** DN-multi-harness-deploy-model §D27 (with its 2026-11-27 and 2026-12-07 amendments),
§D24 (tools from requirement rows), §D28 (SoL-Pi), §D26 and PRD D6 (2026-12-06: tests test features, never
guard); CR-MDB-095 §S1; CR-MDB-089; CR-MDB-098 item 3.

## Context

Model B's generated policy (`modelb_axi/permission_policy.py`, `render_policy`) is rendered into a project's
`.pi/extensions/pi-permission-system/config.json`. It sets `"*": "ask"` and allows the workflow tools by
exact name.

**Measured 2026-12-07** with Pi 1.8.0, pi-permission-system 46.1.1 and pi-lean-ctx 3.12.14. The evidence is
the extension's review log (`~/.pi/agent/extensions/pi-permission-system/logs/`) and its documentation.

- **A trusted project's policy loads and applies.** Each session's `config.resolved` record names Model B's
  project file as found. The tools that only the project file allows (`sandesh_*`, `process`, `web_*`) never
  asked.
- **The tools that still ask:**
  - SoL-Pi's `update_plan` and `obs_recall`;
  - Pi's `codemode`.

  No requirement row names any of them. SoL-Pi has no `sol-pi` row yet: CR-MDB-098, which adds it, is still
  pending. `codemode`, `tool_search` and the MCP resource tools (`list_mcp_resources`,
  `list_mcp_resource_templates`, `read_mcp_resource`) are Pi's built-ins (`docs/mcp.md`). The extension gates
  each of them by its exact name, as it gates any tool that is not on the `mcp` surface. A server's own tools
  (`mcp__<server>__<tool>`) resolve on the `mcp` surface; the policy has no `mcp` key, so they fall to
  `"*": "ask"`.
- **Scripts run through `codemode` are still checked call by call.** In the log, a `codemode` call is followed
  by its scripts' `ctx_read` calls, each with its own `external_directory` ask (2026-12-04 to 2026-12-06).
  A refused call rejects with an `Error` inside the script (Pi's codemode documentation). Model B builds
  nothing for this.
- **A folder pattern does not match the folder itself.** A `<folder>/*` rule allows the folder's contents
  only; a search rooted at `/tmp` or at `~/.crucible` asked (configuration.md § `external_directory`). The
  policy allows `~/.agents/*`, `~/.crucible/*`, `~/.pi/agent/*`, `/tmp/*` and, for a bun-installed Pi,
  `~/.bun/install/*`. It does not allow `~/.pi-lens`, which §D27's 2026-11-27 amendment names, nor lean-ctx's
  archive folder (`~/.local/share/lean-ctx/archives`), whose files the built-in `read` opened, asking each time,
  from 2026-10-06 to 2026-12-06.
- **lean-ctx's tools are checked in both directions.**
  - The extension decides direction by the tool:
    - `read`, `grep`, `find` and `ls` consult `external_directory_read` only;
    - an extension tool consults both directions, and the more restrictive answer wins (configuration.md §
      Directional Path Surfaces).
  - `ctx_read` and `ctx_grep` therefore asked under `~/.agents`, which the policy allows for reading only.
  - The configuration has no way to declare an extension tool's direction.
  - Pi does carry tool annotations, including `readOnlyHint` (`docs/extensions.md` § Tool Exposure). The
    extension does not read them, and pi-lean-ctx does not declare them.
- **lean-ctx's shell is not path-checked at all** (pre-review P3).
  - The extension checks a path only through a tool's top-level `path` argument.
  - It checks a shell-like extension tool as a shell only when its `shellTools` setting names that tool, and
    nothing names `ctx_shell`.
  - The log holds no path check of `ctx_shell` in over 20,000 records.
  - So `ctx_shell`, allowed by name, reads and writes outside the project unchecked.
- **The agent definitions already carry the rule.** Every role template opens with "Reading outside the
  repository (NON-NEGOTIABLE) … use the built-in `read`, `grep`, `find` or `ls`, never a `ctx_*` tool"
  (`generator/templates/*.md.tmpl`, CR-MDB-025). The orchestrator's material, the scaffolded `AGENTS.md`, does
  not.
- **Model B's own rendered policy was stale.** It was not re-rendered after CR-MDB-095. It was re-rendered on
  2026-12-07 and left uncommitted under the CR-MDB-094 rule.

**The user's rulings, 2026-12-07 (§D27):**

- The workflow reads outside the project with the built-in `read` and `grep`. Writing outside the project
  stays on ask for every file tool.
- Model B asks pi-permission-system for a way to declare a tool's direction in the policy (P8: one request,
  config-side).
- `ctx_shell`'s missing path check is stated as a known gap, and a follow-up CR measures gating it (P3).
- This CR runs next.

## Scope

### §S1 — The tools

1. **The policy allows SoL-Pi's `update_plan` and `obs_recall` by exact name.** They are a fixed tuple in
   `permission_policy.py`, since no `sol-pi` row exists. When CR-MDB-098 adds the row, the row supplies them,
   as other rows do (§D24). That move is CR-MDB-098's.
2. **The policy allows Pi's built-in `codemode`, `tool_search`, `list_mcp_resources`,
   `list_mcp_resource_templates` and `read_mcp_resource` by exact name,** as a second fixed tuple.
3. **Both tuples hold whichever shell the policy is rendered for:** the lean-ctx tools, or Pi's `bash` when
   lean-ctx is absent (CR-MDB-045 §S8).
4. **A server's own tools stay on ask.** The policy adds no `mcp` key and no `mcp__*` key. An eda project's own
   servers are CR-MDB-102's (§D27, 2026-11-11).
5. **The ask-set stays as it is:** `sandesh_archive`, `sandesh_unarchive`, and pi-lens's three write-capable
   tools.

### §S2 — The reads outside the project

1. **`external_directory_read` allows each folder Model B's tools read, both the folder itself and its
   contents** (`<folder>` and `<folder>/*`):
   - `~/.agents`, `~/.crucible`, `~/.pi/agent`, `~/.pi-lens`, `~/.local/share/lean-ctx/archives` and `/tmp`;
   - `~/.bun/install`, only for a bun-installed Pi, as today.
2. **Writing stays as it is.** `external_directory_write` stays `{"*": "ask", "/tmp/*": "allow"}`. The policy
   adds no bare `external_directory`, `path` or `path_write` key, since those would widen the write direction.
3. **The rule, stated where the orchestrator's tool preference is stated:**
   > Outside the project folder, read with the built-in `read`, `grep`, `find` and `ls`. The permission policy
   > lets lean-ctx's file tools read outside the project only where writing is allowed too: pi-permission-system
   > checks an extension tool in both directions. lean-ctx's shell is not path-checked (a known gap).

   It is stated in:
   - the lean-ctx section of the scaffolded `AGENTS.md` (`_render_lean_ctx_section`), as its own bullet after
     the reach-tools bullet. The tool-form and reach bullets stay adjacent, because
     `tests/test_project_tools_setup.py` expects them together;
   - Model B's own `AGENTS.md` (§ Runtime/Tooling Preferences);
   - `contracts/lean-ctx.md` (§ Preference order, item 1).

   The agent definitions are not touched: their templates already state it (CR-MDB-025).
4. **The install guide and its copy follow the policy.** `docs/install-guide.md` (the trusted-project
   section, which lists what the policy allows and which outside folders it reads) and `pi-package/README.md`,
   which copies it, are updated as CR-MDB-089 updated them.

### §S3 — The upstream request

The direction gap is closed upstream, not in Model B. The orchestrator drafts one request to
pi-permission-system (gotgenes/pi-packages): a way to declare a tool's direction in the policy, in the spirit of
`commandEffects` (for example `toolEffects: {"ctx_read": "read"}`), naming Pi's `readOnlyHint` annotation as an
alternative. The user approves it before it is filed.

- **Filed:** a develop chore records its link in §D27.
- **Declined or deferred by the user:** the chore records that instead.

Either way, the built-in-read rule stands. A later CR may let the policy declare lean-ctx's read tools once the
extension supports it. This CR does not.

### §S4 — Already done

- **CR-MDB-098 item 3 points here** (its line 78). Its `edit`/`write` statement stays there.
- **Model B's own policy** was re-rendered on 2026-12-07 and stays uncommitted under the CR-MDB-094 rule. The
  orchestrator re-renders it again after GREEN.

## Acceptance criteria

- **AC1 (§S1.1, §S1.2, §S1.3).** `render_policy`, rendered for lean-ctx and without it, allows by exact name
  `update_plan`, `obs_recall`, `codemode`, `tool_search`, `list_mcp_resources`, `list_mcp_resource_templates`
  and `read_mcp_resource`.
- **AC2 (§S1.4, §S1.5).** In both renderings:
  - the permission map has no `mcp` key and no key starting `mcp__`;
  - `sandesh_archive`, `sandesh_unarchive`, `ast_grep_replace`, `lsp_navigation` and `lens_diagnostic_mark`
    are still absent, so they ask.
- **AC3 (§S2.1).** `external_directory_read` allows each of `~/.agents`, `~/.crucible`, `~/.pi/agent`,
  `~/.pi-lens`, `~/.local/share/lean-ctx/archives` and `/tmp`, both the folder and `<folder>/*`.
  - It allows `~/.bun/install` and `~/.bun/install/*` only when `pi` resolves under `~/.bun/install`.
  - Its fallback is `ask`, and it allows no over-broad pattern (the existing set: `*`, `~`, `~/*`, `/`, …).
- **AC4 (§S2.2).** `external_directory_write` is `{"*": "ask", "/tmp/*": "allow"}`, and the permission map
  allows no bare `external_directory`, `path` or `path_write` key.
- **AC5 (§S2.3, §S2.4) — reviewed, not tested** (PRD D6 2026-12-06: no prose guard).
  - The rule is stated in each place §S2.3 lists.
  - The install guide and `pi-package/README.md` list the tools and folders AC1 and AC3 add.
  - The install guide's own module still passes.
- **AC6 (§S3) — the orchestrator's check at the merge sign-off, not VERIFY's.** The request is drafted and
  put to the user. Filing, declining or deferring it is recorded in §D27 by a develop chore.

**Test shape (user, 2026-12-07, at gap analysis; PRD D6, 2026-12-06):**

- AC1–AC4 are tested through `render_policy` and `init`'s rendered file.
- A test asserts the presence or absence of the keys each AC names, and never the exact key set. No test loads
  the installed pi-permission-system.
- RED loosens the two existing exact-set tests to presence checks rather than adding the new names to their
  sets: `test_policy_allows_exactly_the_workflow_tools_and_skill` and
  `test_the_allow_set_is_the_lean_ctx_absent_set_with_the_fourteen`. The fixtures built from
  `expected_allow_tools()` keep working.

**The live check (orchestrator, reviewed).** After GREEN, the orchestrator re-renders Model B's own policy and
starts a new session. It uses the seven tools of AC1 and the built-in `read`, `grep`, `find` and `ls` on each
§S2.1 folder, then reads that session's review log.

- **Pass:** no `permission_request.waiting` entry for any of them.
- **Expected asks, by design:** `ctx_*` file tools outside the project, and `bash`.

The result goes into the merge sign-off.

## Non-goals

- pi-add-dir's and pi-studio's tools (user 2026-11-11: not required); Antigravity's `google_search`,
  `read_url_content` and `generate_image` (the user's own extensions, not a Model B requirement).
- The user's global policy (§D27, CR-MDB-038 §S3).
- The machine-local `config.local.json` and Model B's own scratch folders (`~/.cache/mdb-clean`): the
  user's file, not the generated policy.
- Removing the 2026-11-27 rule that lean-ctx's tools are not let write outside the project: it stands.
- Gating `ctx_shell` (pre-review P3, user 2026-12-07): stated here as a known gap. The follow-up CR,
  CR-MDB-121, measures a `shellTools` entry and what it would prompt.
- `~/.pi/agent/*` lets the agent read Pi's `auth.json` and the global policy, and a non-default
  `PI_CODING_AGENT_DIR` is not covered (pre-review N4). These already exist and are not widened here beyond
  the folder entry.

## Cycle plan

| # | Cycle | Kind | Covers |
| --- | --- | --- | --- |
| 1 | The tools (§S1) | red-green | AC1, AC2 |
| 2 | Reads outside the project (§S2) | red-green | AC3, AC4; AC5 at GREEN |
| 3 | Verify | verify | AC1–AC5 |

No generated agent definition changes, so nothing is re-rendered. The touched files (`permission_policy.py`,
`scaffold.py`, `contracts/lean-ctx.md` and the install guide) have no line-number citations into them, so
nothing is re-pinned. AC6 is the orchestrator's, at the sign-off.
