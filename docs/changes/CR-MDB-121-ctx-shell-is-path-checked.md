# CR-MDB-121 — lean-ctx's shell is path-checked by the permission policy

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-07 by the user's ruling on CR-MDB-105's spec
pre-review, finding P3; DN-multi-harness-deploy-model §D27, amended 2026-12-07). Gap analysis and the spec happen
in order when this CR starts. Pre-review: due (it changes how the workflow's only shell is gated, and the user's
ruling was needed).
**Type:** feature (the generated permission policy)
**Priority:** P1 — release 1.0.0, wave 2, at the end of the wave (orchestrator's placement at filing; the user may
move it; board-authoritative: read `queue`).
**Depends on:** CR-MDB-105.
**Labels:** permission-policy, pi, lean-ctx
**Points:** 5 (orchestrator's filing estimate; the gap analysis re-measures it).
**Design reference:** DN-multi-harness-deploy-model §D27 (2026-12-07); CR-MDB-105 (pre-review P3);
pi-permission-system's `shellTools` (configuration.md § `shellTools` — gating aliased shell tools) and its bash
path projection (§ `external_directory`, ADR 0009).

## Context

pi-permission-system checks a path only through a tool's top-level `path` argument, and checks a shell-like
extension tool as a shell only when its `shellTools` setting names it. No policy names lean-ctx's `ctx_shell`,
which every Model B session uses as its only shell and which the generated policy allows by name. Its commands
therefore read and write outside the project unchecked: the review log holds no path check of it in over 20,000
records. CR-MDB-105 states this as a known gap.

## Scope (seed)

1. **The policy names `ctx_shell` in `shellTools`,** so its commands are projected and gated like `bash`'s: the
   `external_directory` folders, `/tmp` writes and the bash command patterns apply to them.
2. **What the workflow's own commands then need** — the installed Crucible clients, Model B's scripts and the
   scratch folders — is allowed by the generated policy, or stated as an ask.
3. **lean-ctx's file tools also read the scratch folders** (widened 2026-12-11 by the user's ruling, after the user
   allowed `/tmp` with `lean-ctx allow-path`). Whether a path is allowed is a setting of lean-ctx on each machine,
   not something the rule can assume. When lean-ctx refuses a path it has not been allowed, the orchestrator asks
   the user to run `lean-ctx allow-path <dir>` in their own terminal: it is the user's act, machine-wide, and takes
   effect at once. The rule "outside the project folder, read with the built-in `read`, `grep`, `find` and `ls`"
   changes to say this. Three places change together:
   - Model B's `AGENTS.md`;
   - `contracts/lean-ctx.md`;
   - the section `init` renders into every project's `AGENTS.md`.

   Until this CR merges, the rule binds as written.
4. **The guards and the install guide** follow.

## To measure at gap analysis

- What a `shellTools` entry for `ctx_shell` would prompt, against a week of the review log's `ctx_shell` calls
  (their commands' outside paths).
- Whether `ctx_shell`'s argument names match what `shellTools` expects (`command`, `cwd`).
- Whether `bash` command patterns are wanted at all, or only the path projection.
- Whether the permission policy allows lean-ctx's file tools to read a path that lean-ctx allows but where the
  policy allows no write.
- The behaviour units and the re-score.
