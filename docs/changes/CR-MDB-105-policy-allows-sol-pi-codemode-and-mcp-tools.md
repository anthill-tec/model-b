# CR-MDB-105 — The policy allows SoL-Pi's tools, codemode and Pi's own MCP tools, and the workflow reads outside the project with the built-in tools

**Status:** PENDING — spec drafted 2026-12-07 from the gap analysis (filed 2026-11-11 by the user's rulings,
DN-multi-harness-deploy-model §D27, the second 2026-11-11 ruling; widened 2026-11-27 by the user: reads outside
the project folder; amended 2026-12-07 by the user's rulings on the permission investigation, §D27: the reads
outside the project use the built-in tools, and this CR runs next, before CR-MDB-117). Pre-review: due — the gap
analysis needed the user's rulings (2026-12-07), and the CR touches a contract (`contracts/lean-ctx.md`).
**Type:** feature (the generated permission policy, the scaffolded `AGENTS.md`, the generated agent definitions)
**Priority:** P1 — release 1.0.0, wave 2, next (user 2026-12-07; board-authoritative: read `queue`).
**Depends on:** none on the board.
**Labels:** permission-policy, pi, sol-pi, mcp, codemode, lean-ctx
**Points:** 5 (filed 5; re-scored 5 at gap analysis 2026-12-07: two fixed tool tuples, the read map, one rule
sentence rendered in three places, and their guards).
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
  `~/.bun/install/*`. It does not allow `~/.pi-lens`, which §D27's 2026-11-27 amendment names.
- **lean-ctx's tools are checked in both directions.**
  - The extension decides direction by the tool:
    - `read`, `grep`, `find` and `ls` consult `external_directory_read` only;
    - an extension tool consults both directions, and the more restrictive answer wins (configuration.md §
      Directional Path Surfaces).
  - `ctx_read` and `ctx_grep` therefore asked under `~/.agents`, which the policy allows for reading only.
  - The configuration has no way to declare an extension tool's direction.
  - Pi does carry tool annotations, including `readOnlyHint` (`docs/extensions.md` § Tool Exposure). The
    extension does not read them, and pi-lean-ctx does not declare them.
- **Model B's own rendered policy was stale.** It was not re-rendered after CR-MDB-095. It was re-rendered on
  2026-12-07 and left uncommitted under the CR-MDB-094 rule.

**The user's rulings, 2026-12-07 (§D27):**

- The workflow reads outside the project with the built-in `read` and `grep`. Writing outside the project
  stays on ask for every tool.
- Model B asks the upstream projects for a per-tool direction.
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
   - `~/.agents`, `~/.crucible`, `~/.pi/agent`, `~/.pi-lens` and `/tmp`;
   - `~/.bun/install`, only for a bun-installed Pi, as today.
2. **Writing stays as it is.** `external_directory_write` stays `{"*": "ask", "/tmp/*": "allow"}`. The policy
   adds no bare `external_directory`, `path` or `path_write` key, since those would widen the write direction.
3. **The rule, stated where the tool preference is stated:**
   > Outside the project folder, read with the built-in `read`, `grep`, `find` and `ls`. The permission policy
   > lets lean-ctx's tools read outside the project only where writing is allowed too: pi-permission-system
   > checks an extension tool in both directions.

   It is stated in:
   - the lean-ctx section of the scaffolded `AGENTS.md` (`_render_lean_ctx_section`);
   - the lean variant of the agent definitions' tool-discipline line (`generator/templates/builtin-tools.toml`),
     so every generated agent definition carries it. They are re-rendered with `generator/build.py`, and
     Model B's tracked `.pi/agents/python-*` copies are kept byte-identical (the orchestrator's minor
     correction, PRD D6 2026-12-06; the byte-identity checks read them);
   - Model B's own `AGENTS.md` (§ Runtime/Tooling Preferences);
   - `contracts/lean-ctx.md` (§ Preference order, item 1).

### §S3 — Upstream requests

The direction gap is closed upstream, not in Model B. The orchestrator drafts two requests, and the user
approves each before it is filed:

- **pi-permission-system** (gotgenes/pi-packages): let an extension tool's `readOnlyHint` annotation (Pi's
  tool exposure) give it the read direction.
- **lean-ctx** (pi-lean-ctx): declare `readOnlyHint` on its read-only tools (`ctx_read`, `ctx_grep`,
  `ctx_find`, `ctx_ls`, `ctx_search`, `ctx_tree` and the rest).

When both land, a later CR may drop the built-in-read rule. This CR does not.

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
  `~/.pi-lens` and `/tmp`, both the folder and `<folder>/*`.
  - It allows `~/.bun/install` and `~/.bun/install/*` only when `pi` resolves under `~/.bun/install`.
  - Its fallback is `ask`, and it allows no over-broad pattern (the existing set: `*`, `~`, `~/*`, `/`, …).
- **AC4 (§S2.2).** `external_directory_write` is `{"*": "ask", "/tmp/*": "allow"}`, and the permission map
  allows no bare `external_directory`, `path` or `path_write` key.
- **AC5 (§S2.3) — reviewed, not tested** (PRD D6 2026-12-06: no prose guard). The rule is stated in each place
  §S2.3 lists. `generator/build.py --check` is clean, and Model B's `.pi/agents/python-*` copies match the
  re-rendered definitions byte for byte.
- **AC6 (§S3) — reviewed, not tested.** Both requests are drafted and put to the user before the merge
  sign-off. Each is filed only on the user's approval, and its link is recorded in §D27.

**Test shape (PRD D6, 2026-12-06):** AC1–AC4 are tested through `render_policy` and `init`'s rendered file. A
test asserts the presence or absence of the keys each AC names, and never the exact key set.

## Non-goals

- pi-add-dir's and pi-studio's tools (user 2026-11-11: not required); Antigravity's `google_search`,
  `read_url_content` and `generate_image` (the user's own extensions, not a Model B requirement).
- The user's global policy (§D27, CR-MDB-038 §S3).
- The machine-local `config.local.json` and Model B's own scratch folders (`~/.cache/mdb-clean`): the
  user's file, not the generated policy.
- Removing the 2026-11-27 rule that lean-ctx's tools are not let write outside the project: it stands.

## Cycle plan

| # | Cycle | Kind | Covers |
| --- | --- | --- | --- |
| 1 | The tools (§S1) | red-green | AC1, AC2 |
| 2 | Reads outside the project (§S2) | red-green | AC3, AC4; AC5 at GREEN |
| 3 | Verify | verify | AC1–AC6 |

The re-renders (`generator/build.py build`, the `.pi/agents/python-*` copies) are cycle 2's GREEN. There are no
line-number citations into the touched files (`permission_policy.py`, `scaffold.py`, `builtin-tools.toml`,
`contracts/lean-ctx.md`), so nothing is re-pinned.
