# CR-MDB-121 — lean-ctx's shell is path-checked by the permission policy

**Status:** COMPLETED (plan 292, cycles 439–443; VERIFY 442 FIX_REQUIRED, F1, F2, S1 and S2 fixed by the user's
ruling in FIX cycle 443; editable-install run and pre-merge gate 5899 tests, 16,694 results, 0 failed, 1 pending; empty
`HOME` 5889 tests, 18 skips, the home left empty; clean runner 5823 tests, 0 failed, 34 skips; coverage 9746/10497,
92.8%, no drop; merge approved by the user 2026-12-12). Specified 2026-12-12 from the seed (filed 2026-12-07 by the user's ruling on CR-MDB-105's
spec pre-review, finding P3; DN-multi-harness-deploy-model §D27, amended 2026-12-07). Pre-review: ran — it changes
how the workflow's only shell is gated (FOLD-FIRST; P1–P10 folded 2026-12-12).
**Type:** feature (the generated permission policy)
**Priority:** P1 — release 1.0.0, wave 2 (board-authoritative: read `queue`).
**Depends on:** CR-MDB-105.
**Labels:** permission-policy, pi, lean-ctx
**Points:** 13 (8 at the gap analysis; 13 by the user's ruling on the pre-review's P2, 2026-12-12).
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
  - `ctx_shell`'s arguments are `command`, `timeout`, `raw` and `env`; there is no working-directory argument.

**Rulings (user, 2026-12-11/12).**
- **R1:** probe before the spec (done above).
- **R2:** the policy declares `python3` a reader (`commandEffects`), knowing it covers every `python3` command.
  Writes through a redirect are still checked.
- **R3:** the policy allows `bash` (`"bash": "allow"`), and Pi's built-in `bash` leaves a Model B project's tool set,
  so `ctx_shell` stays the only shell. Amends DN §D27's "`bash` stays on ask".
- **R4:** 8 points.

**Pre-review rulings (user, 2026-12-12).**
- **R5 (P1):** every allowed tool that runs a shell command is gated. `process` joins `shellTools` (its command is
  its `command` argument; proven to ask while `process list` still works). `ctx_call`, `lean_ctx` and `ctx_execute`
  join the ask-set: they nest or wrap a command where `shellTools` cannot reach, and the workflow needs none of them.
- **R6 (P2):** Pi has no per-project setting that removes a tool (thirteen settings shapes tried). An owned project
  extension removes `bash` at session start (`setActiveTools`), proven beside pi-permission-system and pi-lean-ctx.
  Points 8 → 13.
- **R7 (P4):** documented commands drop the `env` and `timeout` wrappers, which ask under the shell gate, for plain
  `NAME=value` prefixes or `ctx_shell`'s `env` and `timeout` arguments.
- **R8 (P5):** the seed's scope 3 (lean-ctx's file tools reading an `allow-path` folder) is dropped: `lean-ctx
  allow-path` lifts only lean-ctx's own refusal, and the policy still asks for `ctx_read` outside the project. The
  built-in-read rule stands (DN §D27, upstream gotgenes/pi-packages#1170); only its "known gap" sentence changes.
- **Lineage (P9):** CR-MDB-049 keeps only `bash`'s by-command rules; this CR delivers its shell-tool item.

## Scope

### §S1 — The policy gates every allowed shell

`render_policy` writes three top-level keys, beside `permission` (pi-permission-system loads both from a trusted
project and shallow-merges them by name over the global ones):
- `"shellTools"`: `{"ctx_shell": {"commandArgument": "command"}, "process": {"commandArgument": "command"}}` in the
  lean-ctx rendering; `{"process": {"commandArgument": "command"}}` without lean-ctx (R5);
- `"commandEffects"`: `{"python3": {"effects": "read"}}` in both renderings (R2);

and inside `permission`, `"bash": "allow"` in the lean-ctx rendering (R3). Without lean-ctx, `bash` is already
allowed (CR-MDB-045 §S8). `ctx_call`, `lean_ctx` and `ctx_execute` join `ASK_TOOLS` (R5). `bash` is added in
`render_policy`, not in `workflow_tools`, whose allow-set stays the tools it lists today. The folder checks are
unchanged and now reach the gated shells' commands.

### §S2 — An owned project extension removes Pi's `bash`

In the lean-ctx rendering, `init`, `agents` and `migrate` place an owned `.pi/extensions/` file (Model B's ownership
marker, `place_owned`) that removes `bash` from the session's active tools at `session_start` (R6). Without lean-ctx
they do not place it, and an intact copy is removed. A hand-modified copy is reported and left, as for every owned
file. A hermetic test proves it in a sandboxed Pi session; VERIFY checks it beside the installed
pi-lens and inside a sub-agent session, in a sandbox (the suite cannot load the real packages; decided at RED 440).

### §S3 — The rule's "known gap" sentence and the documented commands

- The sentence "lean-ctx's shell is not path-checked (a known gap)" is replaced, where it stands: Model B's
  `AGENTS.md`, `contracts/lean-ctx.md` and the section `init` renders into every project's `AGENTS.md`. The new
  sentence says `ctx_shell` and `process` are checked as shells, the folder checks included, and that a command
  prefixes `NAME=value` (or passes `ctx_shell`'s `env` and `timeout` arguments) rather than running through `env` or
  `timeout` (R7).
- The built-in-read rule stands (R8).
- Every documented command that runs a Crucible client or a Model B script through `env` or `timeout` is rewritten
  (R7): in Model B's `AGENTS.md` § Testing & QA, the skills and the generator templates.

### §S4 — The install guide and the DN

The install guide's policy paragraph names the gated shells, the `python3` declaration, the removed `bash` and the
three tools now asked about. DN §D27 is amended: its "`bash` stays on ask" bullet is rewritten, and its 2026-12-07
known-gap bullet is closed.

## Acceptance criteria

- **AC1:** the rendered policy's top-level keys are exactly `permission`, `shellTools` and `commandEffects`, with the
  §S1 values in each rendering; `permission` holds `"bash": "allow"` in both; `ctx_call`, `lean_ctx` and
  `ctx_execute` are absent from `permission`. Asserted on the JSON.
- **AC2:** `init`, `agents` and `migrate` place the §S2 extension in a lean-ctx project and not in one without
  lean-ctx; a re-run is unchanged; a hand-modified copy is skipped; `migrate` removes an intact copy from a project
  without lean-ctx. A Pi session in a trusted sandbox project with the extension lists no `bash`.
- **AC3:** the `init`-rendered `AGENTS.md` carries §S3's new sentence and not the old one. Asserted on the render.
- **AC4 (prose, reviewed):** §S3's sentence in Model B's `AGENTS.md` and the contract; the rewritten commands; the
  install guide; the DN amendment.

## Test scope

`test_project_permission_policy`, `test_agents_verb_permission_policy`, `test_project_tools_setup`,
`test_project_registry_schema`, `test_scaffold`, `test_migrate`, `test_install_guide`, `test_lean_ctx_project_config`,
`test_pi_agent_definitions`, `test_pi_hook_runtime`, `test_harness_neutral_skills`, `test_suite_hygiene`,
`test_suite_hermeticity`. Known breaks (P7):
- the checks that `bash` is absent with lean-ctx present;
- the hand-edit fixtures that set `permission.bash = "allow"` (a no-op after §S1: pick another edit);
- the comments on `BUILTIN_FILE_TOOLS` and `workflow_tools`.

## Cycles

1. The policy (§S1; AC1).
2. The extension that removes `bash` (§S2; AC2).
3. The rule, the commands, the guide and the DN (§S3, §S4; AC3, AC4).
4. VERIFY.
