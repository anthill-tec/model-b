# CR-MDB-049 — The permission renderer allows the lean-ctx tools `ctx_call`, `ctx_execute` and `lean_ctx`

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-10-02 into release 1.1.0, wave 3; re-scoped
2026-12-19 by the user's ruling, DN-restructuring-plan). The gap analysis writes the spec when this CR starts.
**Type:** fix (permission policy)
**Priority:** P2 — release 1.1.0, wave 3 (board-authoritative: read `queue`).
**Depends on:** none (board-authoritative: read `queue`, not this line)
**Labels:** permissions, pi, lean-ctx

## Gap analysis

**Analysed:** 2026-12-29, develop at 668e47c. **Goal:** 5 (light to carry). **Genesis's design direction
(Sandesh #3594): folder-checked use where enforcement is verified, review kept where it is not. The conflict with the
user's ruling below is his to settle before wave 3.**

**Measured in the extension's documentation** (`@gotgenes/pi-permission-system` 58.1.1, its README on npm and
`docs/configuration.md` in gotgenes/pi-packages):

- **Which tools can be folder-checked.** `shellTools` gates a tool "at full parity with native `bash`" by its
  `commandArgument`, "the tool's input argument holding the shell command string". `ctx_shell` (`command`) and
  `process` (`command`) qualify, and are gated today. None of the three does: `lean_ctx` takes an argument list,
  `ctx_call` a nested object naming another tool, and `ctx_execute` code in eleven languages, a shell only when its
  language is `shell`. Their enforcement is unproven, so under Genesis's direction they stay at review (ask).
- **Keeping local edits under a managed file.** The extension loads a project-local file after the project file:
  "A `config.local.json` holds personal policy and settings that should not be shared", and its settings screen saves
  there, never to `config.json`. Its `permission` object merges so that a local string replaces the project's. So the
  renderer can own `config.json` whole, while a project's own allows (the three, if the user keeps them) live in
  `config.local.json`, which no render touches. Model B's hand-edit of 2026-12-19 is in `config.json`; moved to the
  local file, the managed file matches its render again and later fixes reach it.
- An unproven command can be classified by declaring it in `commandEffects`.

| Entry point | File and symbol | Today | Intended |
|---|---|---|---|
| The ask-set | `modelb_axi/permission_policy.py` `ASK_TOOLS` | Holds `ctx_call`, `lean_ctx`, `ctx_execute` with `sandesh_archive`, `sandesh_unarchive` and pi-lens's three write tools: "lean-ctx's three shell-wrapping tools" stay at the `*` ask (CR-MDB-121 §S1) | G1 |
| The gated shells | `shell_tools`, `SHELL_COMMAND_ARGUMENT` | `ctx_shell` and `process` allowed, each command path-checked by its `command` argument | Unchanged, or extended under G1(b) |
| The render and its placement | `render_policy`, `place_project_policy` (owner marker, CR-MDB-025 §S6) | A hand-modified file is skipped unless `--force-managed` | Unchanged |
| Model B's own policy | `.pi/extensions/pi-permission-system/config.json` | Hand-modified: the three tools added by hand on 2026-12-19; its marker's hash no longer matches its content (measured), so `modelb-axi agents` skips it, and every later change to the renderer (CR-MDB-151's among them) never reaches it | Re-rendered once with `--force-managed` after the fix, the project-local overlay `config.local.json` kept |

**Found:** the user's ruling of 2026-12-19 ("they stay allowed") and CR-MDB-121 §S1 (they stay at ask, being shells
by another name) disagree. The ruling is the later and binds. But allowed outright, the three run commands with none
of the folder checks CR-MDB-121 gave every allowed shell: `ctx_execute` runs code in eleven languages, `lean_ctx`
runs the lean-ctx program with any arguments, and `ctx_call` invokes any lean-ctx tool by name.

**Kept:** CR-MDB-121's gated shells; CR-MDB-025's owner marker; the `*` ask fallback.
**Overrides:** CR-MDB-121 §S1's ask-set for these three, by the user's ruling of 2026-12-19.
**In scope:** the three tools in the rendered policy; Model B's own policy re-rendered once. **Out of scope:** the
other causes of prompts (CR-MDB-151).
**Points:** 2 under G1(a); 3 under G1(b).

**The choice as it was put (Sandesh #3593):**

- **G1.** (a, recommended) Allow the three outright, as the user ruled: the smallest change, and what the hand-edit
  already does. Their commands are not folder-checked. (b) Allow them as gated shells, each by the argument that holds
  its command, so the folder checks apply: safer, but only where the extension can read that argument (`lean_ctx`'s is
  a list, `ctx_call`'s a nested object, `ctx_execute`'s may not be a shell), which is unmeasured.

## Re-scope (Override / Rationale)

- **Override:** this seed's earlier scope, "a strict per-project permission policy: one shell tool, named commands
  allowed, the rest asks" (user ruling 2026-10-01).
- **Rationale:** CR-MDB-121 delivered the shell-tool part (`ctx_shell` and `process` are path-checked as shells). The
  rest is not taken up. The user consented on 2026-12-19.

## The need

- **Who has it:** every orchestrator session in a project Model B renders the permission policy for.
- **What happens today:** `modelb_axi.permission_policy.render_policy` leaves `ctx_call`, `ctx_execute` and
  `lean_ctx` off the allow list, so each use of them asks the user.
- **Evidence:** on 2026-12-19 a fresh render of Model B's own policy dropped the three allows. The user ruled that
  they stay allowed, and they were added to the rendered file by hand. That file now reads as hand-modified, so a
  later render skips it, and a forced render would drop them again.
- **The goal it serves:** goal 5, light to carry.
