# CR-MDB-094 — The files Model B generates into a project are gitignored

**Status:** PENDING. Filed 2026-10-30 as a seed, from Sandesh's request #1507 (by the user's ruling). Specified
2026-12-09 from the gap analysis, with the user's rulings R1–R4 (DN-multi-harness-deploy-model §D28, amended
2026-12-09).
**Type:** feature (scaffold, `agents`, worktree flow) — a design change
**Priority:** P1 — release 1.0.0, wave 2 (board-authoritative: read `queue`).
**Points:** 8 (scored at gap analysis from none: the managed block, the opt-out, the report, the worktree links and
11 test modules moved off the tracked copies).
**Depends on:** nothing on the board.
**Labels:** scaffold, gitignore, worktrees, pi
**Design reference:** DN-multi-harness-deploy-model §D28 (amended 2026-11-11: no repository commits its `.pi/` or
`.lean-ctx.toml`; amended 2026-12-09 with R1–R4) and §D25's `migrate` managed-block rule; CR-MDB-030 §S6 (`.pi/`
tracked so that worktrees carry it — reversed here); CR-MDB-091 (`.lean-ctx.toml`); CR-MDB-085 §S2.3 (the stack
skills are committed — unchanged); `contracts/worktree-layout.md`.

## Context

Sandesh asked (#1507, 2026-10-30) that the local, per-project files `modelb-axi` renders be gitignored. Today `init`
commits them in its first commit: `.pi/` (the agent definitions, the compiled hook shims, the permission policy),
`.lean-ctx.toml` and `.env`. In a project that was not scaffolded they show up as untracked files, and
`worktree-flow.py status` reports `DIRTY (has WIP)` until someone ignores them by hand. CR-MDB-030 §S6 tracked
`.pi/` on purpose, so that every `git worktree add` checks out the hooks and the agents.

The user ruled (2026-10-30, widened 2026-11-11) that every project ignores them, Model B's own included, and that
worktrees get them another way.

### Measured at gap analysis (2026-12-09, develop `5a8bd07`)

- **Where Pi reads them in a worktree** (installed code: Pi 1.8.0, pi-subagents 26.0.2, pi-permission-system):
  - Pi loads a session's extensions, settings, skills, prompts and themes from `<cwd>/.pi/` only, with no walk to a
    parent directory.
  - Its `.agents/skills` walk stops at the git top level, which in a worktree is the worktree.
  - pi-permission-system reads `<cwd>/.pi/extensions/pi-permission-system/config.json`.
  - A sub-agent that Model B's worktree provider roots in `.worktrees/<cr>` builds its resource loader and settings
    from that directory.
  - **Ignoring `.pi/` therefore costs a worktree its hooks, its permission policy and its `.pi/settings.json`.**
  - The agent definitions are the exception: pi-subagents reads them from the parent session's directory on every
    dispatch.
- **What the verbs write:**
  - `init` writes `.env`, `.envrc`, `.env.local` (already ignored), `.gitignore`, `crucible.toml`, `CHANGELOG.md`,
    `AGENTS.md`, `docs/*/.gitkeep`, `hooks/instances/*.toml`, `hooks/README.md`, `.pi/extensions/*.ts`,
    `.pi/agents/*.md`, the stack skills under `.agents/skills/`, the permission policy, `.lean-ctx.toml`, the release
    workflow and its two scripts, and each sub-project's `.env`, `.envrc` and `AGENTS.md`.
  - `init` then runs `git add -A`. `_render_gitignore` lists neither `.env` nor `.pi/`, so both are committed.
  - `agents` re-renders the agents, the stack skills, the permission policy and `.lean-ctx.toml`.
  - `release-workflow` writes `.github/`.
- **Machine-specific renders:**
  - the agent definitions and the policy depend on the recorded lean-ctx verdict, and the policy also on how Pi was
    installed;
  - `.lean-ctx.toml`;
  - `.env`, which carries the board key and the session identity.

  The stack skills are rendered from the stack alone.
- **The worktree flow:** `worktree-flow.py start` copies `.env` alone (best effort). Nothing refreshes a worktree
  when `agents` re-renders.
- **Model B's own suite without the tracked copies.** Measured on a clone with `.pi/` and `.lean-ctx.toml` untracked
  and gitignored: 5102 tests, 14 failures and 5 errors, in 11 modules (§S5 lists them).

### Rulings (user, 2026-12-09)

- **R1, the ignored set:** `.pi`, `.lean-ctx.toml` and `.env`, which are exactly the machine-specific renders. The
  stack skills, `crucible.toml` and the release workflow stay committed.
- **R2, the worktree carry:** `worktree-flow.py start` links each file into the new worktree as a relative
  symlink, so a re-render reaches every worktree at once.
- **R3, existing tracked copies:** `agents` names each tracked path its block now covers, with the
  `git rm -r --cached` command. It never touches the git index.
- **R4, the opt-out:** a registry key lists the paths Model B leaves out of its block and its report.

## Scope

### §S1 — The managed block

1. **What it lists.** `.gitignore` carries one block that lists the ignored set, one line per path, in this
   order:

   | Line | Why this form |
   |---|---|
   | `/.pi` | no trailing slash, so it also matches a worktree's link (§S4) |
   | `/.lean-ctx.toml` | |
   | `.env` | unanchored, so a monorepo sub-project's `.env` is covered |

   The block omits each path the opt-out key names (§S3).
2. **Its form.** The block sits between the marker lines `# >>> modelb-axi: generated files, kept out of git` and
   `# <<< modelb-axi`. Model B writes nothing outside the markers.
3. **How it is applied.** `scaffold.apply_gitignore_block(root, registry) -> dict` brings a project's `.gitignore`
   to the block:
   - **no file:** creates it holding the block;
   - **a file without the block:** appends the block, after one blank line when the file does not end in one;
   - **a file with the block:** replaces the block's lines in place.

   In every case:
   - the project's own lines are never altered, removed or reordered;
   - a project line that equals a block line is left where it is, and the block carries that line too (no line
     inside the block is duplicated);
   - a second run with the same registry writes nothing.

   The report gives `{"path": ".gitignore", "action": "created" | "added" | "updated" | "unchanged"}`.
4. **`init`.** `_render_gitignore` keeps its own lines and ends with the block: `.env.local`, `.worktrees/`,
   `__pycache__/` and `test-reports/`. Its comment about `.pi/` being tracked (CR-MDB-030 §S6) is replaced by
   one line saying the block keeps the machine-specific renders out of git. The first commit therefore carries
   neither `.env`, `.pi/` nor `.lean-ctx.toml`, whether or not `--no-commit` is given. Everything else `init`
   writes is committed as today.
5. **`agents`.** `agents` applies the block on every run, after its renders, and reports the action in its
   envelope. `--dry-run` reports the action and writes nothing.

### §S2 — Tracked copies are reported, never untracked

1. **The report.** After applying the block, `agents` lists each path that git tracks under a block line, using
   `git ls-files` on the block's paths. When the project is not a git repository, the list is empty.
2. **Where it appears.**
   - The envelope carries `tracked_ignored: [<path>, …]`.
   - When the list is non-empty, stderr carries one line naming the paths and the command that untracks them while
     keeping the files on disk: `git rm -r --cached <path> …`.
3. **What `agents` never does.** It never runs `git rm`, never stages and never commits. A path the opt-out names
   is not listed.

### §S3 — The opt-out key

1. **The key.** `project_schema.toml` gains `TRACKED_RENDERS`:
   - `required = false`, `file = ".env"`, `scope = "root"`, `source = "ask"`, `flag = "--tracked-renders"`;
   - the value is a comma-separated list drawn from `.pi`, `.lean-ctx.toml` and `.env`; empty, the default, means
     none;
   - a validator refuses any other name, naming the three allowed;
   - its `readers` name `init` and `agents`.
2. **No prompt.** `init` never prompts for it: an interactive `init` without the flag writes it empty. This is
   how an optional `ask` key already works (`resolve_registry` reads it from its flag and writes it empty when the
   flag is absent; only `required` ask keys are demanded), as `RELEASE_TARGETS` is.
3. **The effect.** Every path the key names is left out of the block (§S1.1) and out of the report (§S2).
   - An `init` that names `.env` commits its `.env`.
   - A project that sets the key later and re-runs `agents` sees the path's line leave the block.

### §S4 — Worktrees link the ignored files

1. **The links.** `worktree-flow.py start` makes, in the new worktree, a relative symlink for each of `.pi`,
   `.lean-ctx.toml` and `.env` that exists in the main tree and is absent in the worktree. For example, the
   worktree's `.pi` is a link to `../../.pi`. This replaces today's `.env` copy.
2. **What it never does.**
   - It never replaces a file or directory the worktree already has (for instance a path the project tracks under
     its opt-out).
   - It never fails `start`. A link it cannot make is reported on stdout, and `start` continues.
3. **Reporting.** One stdout line per link, naming its target. `--dry-run` prints the links it would make.
4. **Writes through a link.** The write-boundary hook resolves real paths, so a write through a link lands in the
   main tree and is refused like any other write outside the worktree. The spec relies on this as it stands. RED
   proves it with one hook test over a linked `.pi`.
5. **No tracked files are created.** The links are ignored by the block's unslashed lines, so `status` does not
   report the worktree DIRTY because of them. In a project whose `.gitignore` lacks the block (not yet re-rendered),
   the links appear as untracked. `start` then prints one line naming `modelb-axi agents` as the fix.
6. **`finish` and `abort`** remove the worktree as today. The links go with the worktree directory, and the main
   tree's files are untouched.

### §S5 — Model B's own suite passes without its tracked copies

Model B's repository still tracks `.pi/` and `.lean-ctx.toml` until the chore after this CR (DN §D28). Every test
below must pass on a checkout that both has the files and lacks them:

- **Tests that read the files**, and the class that checks the file at Model B's root:
  - instead of the repository's `.pi/agents`, they read a render into a temporary directory, made with the same
    call `agents` makes (`agents.render_project` or its helper in `tests/_helpers.py`), and compare that;
  - `ModelBOwnLeanCtxConfigTest`, which checks the file at Model B's root, is removed with a
    `# MIGRATED at CR-MDB-094` note. The scaffold's lean-ctx config tests already cover the render.

  | Module | Class |
  |---|---|
  | `test_axi_envelope_read_whole` | `RenderedOutputDisciplineTest` |
  | `test_verify_spec_pre_review_mode` | `VerifyPreReviewSectionTest` |
  | `test_client_run_rule` | `RenderedDefinitionsCarryTheRunRuleTest` |
  | `test_harness_neutral_skills` | `RegenerationCleanTest` |
  | `test_pi_agent_definitions` | `RoleLeanCtxToolsTest`, `ShippedSkillsOnlyS9Test` |
  | `test_skill_frontmatter` | `FrontmatterTreeTest` |
  | `test_lean_ctx_project_config` | `ModelBOwnLeanCtxConfigTest` |

- **Text gates whose surface list names `.pi/agents`:**
  - the classes are `test_harness_neutral_skills`' `ClaudeHomePathGateTest`, `ClaudeMdGateTest` and
    `CrucibleWrapperRetiredTest`, `test_raw_runner_guard`'s `GuardedSetTest`, and
    `test_worktree_layout_and_bundles`' `LegacyWorktreeSegmentGateTest`;
  - each drops `.pi/agents` from the surface it requires, with a MIGRATED note. Its text is a render of
    `generator/agents/`, which the gates already read;
  - `PI_AGENTS_DIR` in `test_orchestrator_references` and `test_stack_reference_material` goes the same way.
- **No test asserts that Model B tracks or ignores these files.** Only the chore changes that.

### §S6 — The surfaces that state the old rule

All prose, reviewed rather than tested:

- **CR-MDB-030 §S6:** its record is DN §D28's amendment of 2026-12-09, already written.
- **`_render_gitignore`:** its comment, and the docstrings of `plan_files` and `_emit` that say "committed set" (§S1.4).
- **`contracts/worktree-layout.md`:** a short section on how a worktree gets the ignored files (the §S4 links), and
  what a write through one meets.
- **The install guide's project-trust section:** one sentence saying the hooks and the policy are not committed,
  and that a worktree reaches them through a link.
- **The sub-agent procedure or the orchestration reference that describes `start`:** where it names the `.env`
  copy, it names the links instead.

## Acceptance criteria

- **AC1 — the block.**
  - `apply_gitignore_block` gives each of the four outcomes, `created`, `added`, `updated` and `unchanged`, on
    temporary projects.
  - Project lines before and after the block are kept byte for byte.
  - A second run writes nothing.
  - A scaffolded project's `.gitignore` ends with the block.
  - `git check-ignore` confirms that `.pi`, `.lean-ctx.toml`, `.env` and a sub-project's `.env` are ignored in it.
  - Its first commit carries none of them, and everything else it wrote.
- **AC2 — `agents`.** On a project with no block, `agents` adds it and reports `added`. On a project that tracks
  `.pi/agents/x.md` and `.lean-ctx.toml`:
  - the envelope's `tracked_ignored` names both;
  - stderr carries the `git rm -r --cached` line;
  - the git index is unchanged.

  `--dry-run` writes nothing.
- **AC3 — the opt-out.**
  - `--tracked-renders .env` scaffolds a project whose block omits `.env` and whose first commit carries `.env`.
  - `TRACKED_RENDERS=.pi` set later leaves `/.pi` out of the block and out of the report on the next `agents` run.
  - An unknown name is refused, naming the three.
- **AC4 — the worktree links.** In a temporary repository with the block:
  - `start` links `.pi`, `.lean-ctx.toml` and `.env` (relative links, resolving to the main tree's files);
  - `status` does not report the worktree DIRTY;
  - a path the worktree already has is left alone;
  - a missing source makes no link;
  - `--dry-run` makes none;
  - `abort` leaves the main tree's files untouched.

  Without the block, `start` names `modelb-axi agents`. The write-boundary hook refuses a write through the linked
  `.pi` (§S4.4).
- **AC5 — Model B's suite without its copies.** The full suite passes on a clone of the branch with `.pi/` and
  `.lean-ctx.toml` untracked and gitignored, as well as on the branch itself. VERIFY measures this.
- **AC6 — the surfaces** in §S6 state the new rule (reviewed, not tested).

## Non-goals

- Untracking Model B's own `.pi/` and `.lean-ctx.toml`, and the `AGENTS.md` SoL-Pi interim sentence: the chore after
  this CR (DN §D28).
- Re-rendering the hook wiring in an existing project: `migrate`, CR-MDB-082, which will apply the block too.
- `crucible.toml`, the stack skills and the release workflow, which stay committed (R1).
- `.pi/sol-pi.json`, which SoL-Pi's setup writes: it falls under the block's `/.pi`, and Model B writes nothing
  into it.

## Cycles

| # | Label | Kind |
|---|---|---|
| 1 | The ignored block, the report and the opt-out (§S1–§S3) | red-green |
| 2 | Worktrees link the ignored files (§S4, §S6) | red-green |
| 3 | Model B's suite without its tracked copies (§S5) | red-green |
| 4 | VERIFY | verify |
