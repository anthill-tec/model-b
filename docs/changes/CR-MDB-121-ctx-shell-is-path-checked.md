# CR-MDB-121 — lean-ctx's shell is path-checked by the permission policy

**Status:** PENDING. Specified 2026-12-12 from the seed (filed 2026-12-07 by the user's ruling on CR-MDB-105's
spec pre-review, finding P3; DN-multi-harness-deploy-model §D27, amended 2026-12-07). Pre-review: due — it changes
how the workflow's only shell is gated.
**Type:** feature (the generated permission policy)
**Priority:** P1 — release 1.0.0, wave 2 (board-authoritative: read `queue`).
**Depends on:** CR-MDB-105.
**Labels:** permission-policy, pi, lean-ctx
**Points:** 8 (re-scored at the gap analysis by the user's ruling, 2026-12-11).
**Design reference:** DN-multi-harness-deploy-model §D27 (2026-12-07); CR-MDB-105 (pre-review P3);
pi-permission-system's `shellTools` (configuration.md § `shellTools` — gating aliased shell tools) and its bash
path projection (§ `external_directory`, ADR 0009).

## Context

pi-permission-system checks a path only through a tool's top-level `path` argument, and checks a shell-like
extension tool as a shell only when its `shellTools` setting names it. No policy names lean-ctx's `ctx_shell`,
which every Model B session uses as its only shell and which the generated policy allows by name. Its commands
therefore read and write outside the project unchecked: the review log holds no path check of it in over 20,000
records. CR-MDB-105 states this as a known gap.

## Gap analysis (2026-12-11/12)

**Measured.**
- **A week of `ctx_shell` calls** (506 sessions, 20,110 calls): 8,024 name a path outside the project. Simulated
  against the policy's read and write folders and the extension's pure-reader core, about 4,986 would ask. 3,149 of
  those (63%) are `python3` runs of the Crucible clients and Model B's scripts, which ask only because `python3` is
  not a known reader.
- **A sandboxed probe** (Pi 1.9.1, a temporary agent directory, a throwaway project; a stub model):
  - naming `ctx_shell` in `shellTools` makes the `bash` rules decide its commands; the policy's
    `"ctx_shell": "allow"` no longer counts;
  - Model B's policy has no `bash` key, so every `ctx_shell` command then falls to `"*": "ask"`, even `echo hi`;
  - `"bash": "allow"` restores them, with the folder checks still applied (`cat ~/.bashrc` still asks);
  - a `bash` allow cannot be scoped to `ctx_shell`: it opens Pi's own `bash` too, which the policy never hides;
  - `"commandEffects": {"python3": {"effects": "read"}}` lets `python3 ~/.crucible/clients/…` pass under the
    read folders; without it the path is unproven and asks;
  - `ctx_shell`'s only argument is `command`; there is no working-directory argument.

**Rulings (user, 2026-12-11/12).**
- **R1:** probe before the spec (done above).
- **R2:** the policy declares `python3` a reader (`commandEffects`), knowing it covers every `python3` command.
  Writes through a redirect are still checked.
- **R3:** the policy allows `bash` (`"bash": "allow"`), and Pi's built-in `bash` leaves a Model B project's tool set,
  so `ctx_shell` stays the only shell. How Pi takes a tool out for one project is confirmed at the pre-review; if
  Pi has no per-project setting, the user rules again before RED. Amends DN §D27's "`bash` stays on ask".
- **R4:** 8 points.

## Scope

### §S1 — The policy gates `ctx_shell` as a shell

`render_policy` adds, beside `permission`:
- `"shellTools": {"ctx_shell": {"commandArgument": "command"}}` (lean-ctx rendering only; `ctx_shell` has no
  working-directory argument);
- `"commandEffects": {"python3": {"effects": "read"}}` (both renderings; R2);

and inside `permission`, `"bash": "allow"` (both renderings; R3). The folder checks (`external_directory_read`,
`external_directory_write`) are unchanged and now reach `ctx_shell`'s commands.

### §S2 — Pi's built-in `bash` leaves a Model B project's tool set

In the lean-ctx rendering, the project's Pi configuration that `init`, `agents` and `migrate` render keeps Pi's
`bash` tool out of the session (R3), by the per-project setting Pi offers. Without lean-ctx, `bash` stays: it is
then the only shell. If the pre-review finds no per-project setting, the user rules before RED.

### §S3 — lean-ctx's file tools read a path the user allowed

The rule "outside the project folder, read with the built-in `read`, `grep`, `find` and `ls`" becomes: outside the
project, read with lean-ctx's file tools where lean-ctx allows the path; where it refuses one, ask the user to run
`lean-ctx allow-path <dir>` in their own terminal (machine-wide, the user's act, effective at once), and until then
read with the built-in tools. It changes together in Model B's `AGENTS.md`, `contracts/lean-ctx.md` and the section
`init` renders into every project's `AGENTS.md`.

### §S4 — The install guide and the DN

The install guide's policy paragraph names the shell gating, the `python3` declaration and the removed `bash`. DN
§D27 is amended: `bash` is allowed by the policy and removed from the tool set; `ctx_shell` is path-checked.

## Acceptance criteria

- **AC1:** the rendered policy (lean-ctx) carries exactly the §S1 `shellTools`, `commandEffects` and `"bash":
  "allow"`; the rendering without lean-ctx carries the last two and no `shellTools`. Asserted on the JSON.
- **AC2:** `init`, `agents` and `migrate` render the §S2 setting into a lean-ctx project and not into one without
  lean-ctx; a re-run is unchanged.
- **AC3:** the §S3 rule's text is identical in its three places (whitespace collapsed); the old sentence is gone.
- **AC4 (prose, reviewed):** §S4's install-guide paragraph and the DN amendment.

## Test scope

`test_project_permission_policy`, `test_agents_verb_permission_policy`, `test_project_tools_setup`,
`test_project_registry_schema`, `test_scaffold`, `test_migrate`, `test_install_guide`, `test_lean_ctx_project_config`,
`test_harness_neutral_skills`, `test_suite_hygiene`, `test_suite_hermeticity`, and every module the gap analysis
or RED finds pinning the policy or the rule's text.

## Cycles

1. The policy and the tool set (§S1, §S2; AC1, AC2).
2. The rule, the guide and the DN (§S3, §S4; AC3, AC4).
3. VERIFY.
