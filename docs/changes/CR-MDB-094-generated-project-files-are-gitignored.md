# CR-MDB-094 — The files Model B generates into a project are gitignored

**Status:** COMPLETED (plan 280, cycles 386–390; VERIFY 389 found F1–F4 and N1–N5: F1, a stale bytecode cache, was
cleared; the rest were fixed by the user's ruling in FIX cycle 390; editable-install run 5145 tests, 0 failed, 1 skip;
pre-merge gate 5145 tests, 13,971 results, 0 failed, 1 pending; empty `HOME` 5145 tests, 13 skips, the home left
empty; clean runner 5082 tests, 0 failed, 28 skips; coverage 7323/7915, 92.5%; merge approved by the user
2026-12-09).
- Filed 2026-10-30 as a seed, from Sandesh's request #1507, by the user's ruling.
- Specified 2026-12-09 from the gap analysis, with the user's rulings R1–R4.
- Pre-review: FOLD-FIRST, with findings P1–P16. They were folded on 2026-12-09, with the user's rulings R5–R8 on
  P4–P6, the points and the two additions.
- The rulings are recorded in DN-multi-harness-deploy-model §D28, amended 2026-12-09.

**Type:** feature (scaffold, `agents`, permission policy, worktree flow). A design change.
**Priority:** P1, release 1.0.0, wave 2. The board is authoritative: read `queue`.
**Points:** 13. Scored at the gap analysis from none, at 8, then re-scored at pre-review to 13. The increase comes
from:
- sub-project `.env` files;
- links made only where they are ignored;
- the in-worktree refusal;
- the policy reads;
- the behaviour tests to change.

**Depends on:** nothing on the board.
**Labels:** scaffold, gitignore, worktrees, pi
**Design reference:**
- DN-multi-harness-deploy-model §D28, amended 2026-11-11 (no repository commits its `.pi/` or `.lean-ctx.toml`)
  and 2026-12-09 (R1–R8);
- §D25's `migrate` managed-block rule;
- CR-MDB-030 §S6 (`.pi/` tracked so that worktrees carry it), which this CR reverses;
- CR-MDB-091 (`.lean-ctx.toml`);
- CR-MDB-085 §S2.3 (the stack skills are committed), unchanged;
- `contracts/worktree-layout.md`.

## Context

Sandesh asked (#1507, 2026-10-30) that the local, per-project files `modelb-axi` renders be gitignored.

Today `init` commits them in its first commit:
- `.pi/`: the agent definitions, the compiled hook shims and the permission policy;
- `.lean-ctx.toml`;
- `.env`.

In a project that was not scaffolded, they show up as untracked files, and `worktree-flow.py status` reports
`DIRTY (has WIP)` until someone ignores them by hand. CR-MDB-030 §S6 tracked `.pi/` on purpose, so that every
`git worktree add` checks out the hooks and the agents.

The user ruled (2026-10-30, widened 2026-11-11) that every project ignores them, Model B's own included, and that
worktrees get them another way.

### Measured at gap analysis and pre-review (2026-12-09, develop `5a8bd07`)

- **Where Pi reads them in a worktree.** Checked in the installed code: Pi 1.8.0, pi-subagents 26.0.2,
  pi-permission-system and lean-ctx.
  - Pi loads a session's extensions, settings, skills, prompts and themes from `<cwd>/.pi/` only. It never looks in
    a parent directory.
  - Its `.agents/skills` walk stops at the git top level, which in a worktree is the worktree.
  - pi-permission-system reads `<cwd>/.pi/extensions/pi-permission-system/config.json`.
  - A sub-agent that Model B's worktree provider roots in `.worktrees/<cr>` builds its resource loader and settings
    from that directory.
  - **So ignoring `.pi/` costs a worktree its hooks, its permission policy and its `.pi/settings.json`.**
  - The agent definitions are the exception: pi-subagents reads them from the parent session's directory on every
    dispatch.
  - Every one of these readers follows a symlinked `.pi` and `.lean-ctx.toml`.
  - Pi's project trust still resolves through the ancestors.
  - lean-ctx trust is pinned per path, so a worktree reads its `.lean-ctx.toml` untrusted. It carries no sensitive
    key, so nothing is lost.
  - pi-permission-system judges a path on its resolved form. A native read through a link therefore counts as a read
    outside the project.
- **What git matches:**

  | Line | `.pi` directory | `.pi` symlink | `sub/.env` | `.env.local` |
  |---|---|---|---|---|
  | `/.pi` | ignored | ignored | | |
  | `.pi/`, as Sandesh has it | ignored | **not** ignored | | |
  | `.env`, unanchored | | | ignored, at any depth | not matched |

- **What the verbs write:**
  - `init` writes `.env`, `.envrc`, `.env.local` (already ignored), `.gitignore`, `crucible.toml`, `CHANGELOG.md`,
    `AGENTS.md`, `docs/*/.gitkeep`, `hooks/instances/*.toml` and `hooks/README.md`;
  - it also writes `.pi/extensions/*.ts`, `.pi/agents/*.md`, the stack skills under `.agents/skills/`, the
    permission policy and `.lean-ctx.toml`;
  - and the release workflow with its two scripts, and each sub-project's `.env`, `.envrc` and `AGENTS.md`.
  - `init` then runs `git add -A`. `_render_gitignore` lists neither `.env` nor `.pi/`, so both are committed.
  - `init` replaces any existing `.gitignore`.
  - `agents` re-renders the agents, the stack skills, the permission policy and `.lean-ctx.toml`. It has no
    `--dry-run`.
- **Machine-specific renders:**
  - the agent definitions and the policy depend on the recorded lean-ctx verdict, and the policy also on how Pi was
    installed;
  - `.lean-ctx.toml`;
  - `.env`, which carries the board key and the session identity.

  The stack skills are rendered from the stack alone.
- **The worktree flow.** `worktree-flow.py start` copies only `.env`, as a best effort. Nothing refreshes a worktree
  when `agents` re-renders.
  - Without the block, a link shows as untracked (`?? .pi`). `finish` then refuses, and `git worktree remove` fails.
  - With the block, both succeed, and the main tree's files survive.
- **Untracking.** A file untracked on `develop` but still tracked on `master` is overwritten by checking out
  `master`, and deleted by switching back.
- **Model B's own suite without its tracked copies.** Measured on a clone with `.pi/` and `.lean-ctx.toml` untracked
  and gitignored: 5102 tests, 14 failures and 5 errors, in 13 classes across 9 modules (§S5).
  - Two more modules pass there without checking anything: their `.pi/agents` glob finds nothing.
  - The five `.pi/agents/python-*` files are byte-identical to `generator/agents/` today.

### Rulings (user, 2026-12-09)

- **R1, the ignored set:** `.pi`, `.lean-ctx.toml` and `.env`, exactly the machine-specific renders. The stack
  skills, `crucible.toml` and the release workflow stay committed.
- **R2, the worktree carry:** `worktree-flow.py start` links them into the new worktree as relative symlinks, so a
  re-render reaches every worktree at once.
- **R3, existing tracked copies:** `agents` names each tracked path its block now covers, with the
  `git rm -r --cached` command, and never touches the git index.
- **R4, the opt-out** names the paths Model B leaves out of its block and its report.
- **R5 (on P5): the opt-out lives in the committed block** as a marker line, not in `.env`. That way every clone and
  machine reads the same choice. No registry key is added.
- **R6 (on P4, P6): `.env` stays ignored.**
  - The advice to untrack it says to back it up first, and to untrack on `master` and `develop` together.
  - The docs say a clone recreates its `.env` by hand until `migrate` (CR-MDB-082) can.
- **R7: 13 points**, with the pre-review's corrections folded in.
- **R8, two additions:**
  - `.lean-ctx/`, lean-ctx's cache directory, joins the block;
  - the rendered policy allows reads of the main tree's linked files.

## Scope

### §S1 — The managed block

1. **What it lists.** The block lists these lines, one per path, in this order:

   | Line | Path | Why this form |
   |---|---|---|
   | `/.pi` | `.pi` | no trailing slash, so it also matches a worktree's link (§S4) |
   | `/.lean-ctx.toml` | `.lean-ctx.toml` | |
   | `/.lean-ctx/` | `.lean-ctx` | lean-ctx's cache directory (R8); never linked |
   | `.env` | `.env` | unanchored, so it also covers every sub-project's `.env` |

   Each path the opt-out names (§S3) is left out.
2. **Its form.**
   - The block opens with the marker line `# >>> modelb-axi: generated files, kept out of git` and closes with
     `# <<< modelb-axi`. Model B writes nothing outside the markers.
   - With an opt-out, the line after the start marker is `# tracked: <path>, <path>` (§S3).
   - When every path is opted out, the block holds only that line.
3. **The function.** `scaffold.apply_gitignore_block(root, tracked) -> dict` brings a project's `.gitignore` to the
   block:
   - **no file:** it creates the file holding the block;
   - **a file without the block:** it appends the block, after one blank line when the file does not end in one.
     A file with no final newline gets one first. An empty file is treated as absent: it ends up holding only the
     block;
   - **a file with the block:** it replaces the lines between the markers.

   In every case:
   - the project's own lines are never altered, removed or reordered;
   - a project line that equals a block line stays where it is, and the block carries the line too;
   - a second run with the same input writes nothing;
   - a start marker with no end marker, or a second block, is refused with `ScaffoldError` before any write.

   It returns `{"path": ".gitignore", "action": "created" | "added" | "updated" | "unchanged"}`. `tracked` is a
   sequence of the §S3.1 names in their canonical form. The callers validate it: `init` validates its flag, and
   `agents` validates the marker it read, refusing an unknown name with exit 2 before any write.
4. **`init`.**
   - `_render_gitignore(tracked)` keeps its own lines (`.env.local`, `.worktrees/`, `__pycache__/`, `test-reports/`)
     and ends with the block.
   - Its comment that `.pi/` is tracked (CR-MDB-030 §S6) is replaced by one line saying the block keeps the
     machine-specific renders out of git.
   - When the target already holds a `.gitignore`, `init` no longer replaces it. It appends each of its own lines
     that the file lacks, outside the block, once, and then applies the block.
   - The first commit therefore contains none of `.env`, `.pi/`, `.lean-ctx.toml` or a sub-project's `.env`, unless
     opted out. Everything else `init` writes is committed as today.
   - With `--no-commit`, nothing is staged, as today.
5. **`agents`.** `agents` applies the block on every run, after its renders, reading the opt-out from the block
   already in the file.
   - Its envelope gains `gitignore: {path, action}`. `.gitignore` is never listed in `written`.
   - When the action is `created`, `added` or `updated`, stderr says to commit `.gitignore`. A worktree made from a
     base without the block gets no links (§S4.5), and an uncommitted change leaves the main tree DIRTY for
     `finish`.
   - `agents` has no `--dry-run`, and this CR adds none. `migrate` (CR-MDB-082) brings one.
6. **`agents` refuses inside a worktree.** Run in a linked worktree, where `git rev-parse --git-dir` differs from
   `--git-common-dir`, `agents` refuses with exit 2 before any write, naming the main tree to run it from. Inside a
   worktree its writes would replace the links with regular files, or write into the main tree through them.

### §S2 — Tracked copies are reported, never untracked

1. **The report.** After applying the block, `agents` lists every tracked file that a block line covers. It uses
   `git ls-files -ci --exclude-standard`, filtered to the block's paths, so it finds every sub-project's `.env`
   too. A project that is not a git repository gets an empty list.
2. **Where it goes.**
   - The envelope carries `tracked_ignored: [<file>, …]`, one entry per tracked file, as git lists it.
   - When the list is not empty, stderr carries the command that untracks the files and keeps them on disk:
     `git rm -r --cached <path> …`. Paths under `.pi` collapse to `.pi`.
   - Each command comes with these warnings (R6):
     - untrack on `master` and `develop` together, because a checkout of a branch that still tracks a file
       overwrites the local copy, and a switch back deletes it;
     - after such a loss, `modelb-axi agents` re-renders `.pi` and `.lean-ctx.toml`;
     - when `.env` is named, back it up first, because no verb recreates it.
3. **Never.** `agents` never runs `git rm`, never stages and never commits. An opted-out path is not listed.

### §S3 — The opt-out is in the committed block

1. **The marker.**
   - The block's optional `# tracked: <path>, …` line names the paths Model B leaves out of the block and out of
     the report.
   - Its paths are drawn from `.pi`, `.lean-ctx.toml`, `.lean-ctx` and `.env`, comma-separated, in the §S1.1
     order.
   - A trailing slash is dropped.
   - Any other name is refused with `ScaffoldError`, exit 2, before any write, naming the four.
2. **Setting it.**
   - `init --tracked-renders <csv>` seeds the marker. There is no prompt: without the flag there is no marker.
   - Afterwards the project edits the marker line itself, and `agents` keeps whatever the marker says.
   - No registry key is added.
3. **The effect.**
   - An `init` that names `.env` commits its `.env`.
   - Adding `.pi` to the marker later makes the next `agents` run drop `/.pi` from the block and from the report.

### §S4 — Worktrees link the ignored files

1. **The links.** `worktree-flow.py start` makes relative symlinks in the new worktree:
   - for each of `.pi`, `.lean-ctx.toml` and `.env` present in the main tree;
   - for each sub-project `.env` in the main tree that git ignores, found with
     `git ls-files -oi --exclude-standard` filtered to `.env` names.

   For example, the worktree's `.pi` is a link to `../../.pi`, and `<sub>/.env` to `../../../<sub>/.env`. The links
   replace today's `.env` copy. `.lean-ctx/` is a cache and is never linked.
2. **The guards.**
   - A link is made only where the path is absent in the worktree.
   - It is made only where the worktree's own checkout ignores it: `git -C <wt> check-ignore -q <path>`, which reads
     the committed `.gitignore` at the base.
   - It never replaces a file or directory the worktree already has.
   - It never fails `start`. A link it cannot make is reported, and `start` continues.
3. **Reporting.**
   - `start` prints one stdout line per link, naming its target.
   - `--dry-run` prints the links it would make. It decides "the worktree already has it" from
     `git cat-file -e <base>:<path>`, and "ignored" against the base's committed `.gitignore`, the file the worktree
     will hold, not the main tree's working copy (VERIFY N5).
4. **Writes through a link.** The write-boundary hook resolves real paths, so a write through a link lands outside
   the worktree and is refused. Two limits apply:
   - the hook is emitted only in multi mode, which is where worktrees apply;
   - it allows `/tmp` and `$TMPDIR` unconditionally.

   RED's hook test therefore keeps its main tree outside `/tmp` and `$TMPDIR`.
5. **A base without the block.** Where `check-ignore` fails, `start` makes no link for that path. It prints one line
   naming `modelb-axi agents` and committing `.gitignore` as the fix. An unignored link would stop `finish` and
   `abort`.
6. **`finish` and `abort`** remove the worktree as today. The links go with it, and the main tree's files are
   untouched.

### §S5 — The rendered policy allows reads of the linked files (R8)

`permission_policy.render_policy` gains the project root. `external_directory_read` allows reading:
- the root's `.pi` folder and everything in it;
- the root's `.lean-ctx.toml`;
- every `.env` under the root.

Each entry uses the same folder form as the existing read entries, and the policy stays machine-specific and
gitignored. `place_project_policy` passes the root it writes under. A sub-agent's native read through a link then
asks nothing.

### §S6 — Model B's own suite passes without its tracked copies

Model B's repository tracks `.pi/` and `.lean-ctx.toml` until the chore after this CR (DN §D28). Every test below
must pass on a checkout with the files and on one without them.

- **One render test replaces four.**
  - `RenderedDefinitionsCarryTheRunRuleTest` (`test_client_run_rule`) is rewritten to render the python agents into
    a temporary directory, with the call `agents` makes, and compare them byte for byte with `generator/agents/`.
  - The render helper is new in `tests/_helpers.py`.
  - These three are removed, each with a `# MIGRATED at CR-MDB-094` note naming the one that remains:
    - `RenderedOutputDisciplineTest`'s `.pi/agents` test (`test_axi_envelope_read_whole`), whose other tests read
      in-memory renders and stay (read at cycle 388);
    - `RegenerationCleanTest`'s `.pi/agents` test (`test_harness_neutral_skills`);
    - `ShippedSkillsOnlyS9Test.test_s9_pi_agents_equal_the_agents_render_for_python` (`test_pi_agent_definitions`).
- **Reads moved to a render or to `generator/agents/`:**
  - `VerifyPreReviewSectionTest` (`test_verify_spec_pre_review_mode`);
  - `RoleLeanCtxToolsTest` and `ShippedSkillsOnlyS9Test.test_s9_no_rendered_definition_names_an_unshipped_skill`
    (`test_pi_agent_definitions`);
  - `FrontmatterTreeTest`'s `.pi/agents` test (`test_skill_frontmatter`).
- **`ModelBOwnLeanCtxConfigTest`** (`test_lean_ctx_project_config`): its two tests that read Model B's own file are
  removed with a MIGRATED note; the scaffold's lean-ctx config tests cover the render. Its two sdist tests read no
  tracked file and stay, as `SdistLeanCtxConfigTest` (read at cycle 388).
- **Text gates.** These drop `.pi/agents` from the surface they require, with a MIGRATED note, because its text is a
  render of `generator/agents/`, which they already read:
  - `ClaudeHomePathGateTest`, `ClaudeMdGateTest` and `CrucibleWrapperRetiredTest` (`test_harness_neutral_skills`);
  - `GuardedSetTest` (`test_raw_runner_guard`);
  - `LegacyWorktreeSegmentGateTest` (`test_worktree_layout_and_bundles`).

  `PI_AGENTS_DIR` in `test_orchestrator_references` and `test_stack_reference_material` goes the same way.
- **No test asserts that Model B tracks or ignores these files.** Only the chore changes that.

### §S7 — The surfaces that state the old rule

All prose, and reviewed rather than tested, except the rendered `.env` header, which is tested.

- **CR-MDB-030 §S6:** its record is DN §D28's amendment of 2026-12-09, already written.
- **`scaffold.py`:**
  - `_render_gitignore`'s comment (§S1.4);
  - the docstrings of `plan_files` and `_emit` that say "committed set";
  - `_render_env`'s docstring ("the COMMITTED `.env` registry");
  - the `PROJECT_STACKS_KEY` comment;
  - **the rendered `.env` header** `# Project naming registry (CR-MDB-013 scaffold; committed).`, which says
    gitignored instead and is asserted exactly.
- **`project_schema.toml`'s header:** `.env` is gitignored too.
- **`contracts/worktree-layout.md`:**
  - the links and their `../../` depth, a new consumer;
  - what a write through a link meets;
  - why the policy allows reads of the main tree's files;
  - lean-ctx trust is per worktree.
- **The install guide's project-trust section:**
  - the hooks and the policy are not committed, and a worktree reaches them through a link;
  - a clone recreates its `.env` by hand until `migrate` can (R6).
- **`orchestration-common.md`:** "A fresh worktree lacks the gitignored dependencies (…, `.env`)" names the links,
  which carry `.env`, `.pi` and `.lean-ctx.toml`.

## Acceptance criteria

- **AC1 — the block.**
  - `apply_gitignore_block` gives each of the four outcomes on temporary projects.
  - Project lines before and after the block are kept byte for byte.
  - A second run writes nothing.
  - An unclosed or doubled block is refused before any write.
  - A scaffolded project's `.gitignore` ends with the block. `git check-ignore` confirms that `.pi`,
    `.lean-ctx.toml`, `.lean-ctx/`, `.env` and a sub-project's `.env` are ignored.
  - Its first commit contains none of them and everything else it wrote.
  - `init` into a target with a `.gitignore` keeps that file's lines and adds its own lines and the block.
  - The rendered `.env` header says gitignored.
- **AC2 — `agents`.**
  - On a project with no block, `agents` adds it, and the envelope's `gitignore.action` is `added`.
  - On a project that tracks `.pi/agents/x.md`, `.lean-ctx.toml` and `sub/.env`:
    - `tracked_ignored` names all three;
    - stderr carries the `git rm -r --cached` line with its warnings;
    - the git index is unchanged.
  - Run inside a linked worktree, `agents` exits 2 and writes nothing.
- **AC3 — the opt-out.**
  - `init --tracked-renders .env` scaffolds a project whose block carries `# tracked: .env`, omits `.env`, and
    whose first commit includes `.env`.
  - A marker edited to name `.pi` leaves `/.pi` out of the block and the report on the next `agents` run.
  - An unknown name is refused, naming the four.
- **AC4 — the worktree links.** In a temporary repository with the block committed:
  - `start` links `.pi`, `.lean-ctx.toml`, `.env` and a sub-project's ignored `.env` (relative links that resolve
    to the main tree's files);
  - `status` does not report the worktree DIRTY;
  - a path the worktree already has is left alone;
  - a missing source makes no link;
  - `--dry-run` makes none;
  - `abort` leaves the main tree's files untouched.

  From a base without the block, `start` makes no link and names `modelb-axi agents`. In multi mode, the
  write-boundary hook refuses a write through the linked `.pi`, with the main tree outside `/tmp`.
- **AC5 — the policy.** A policy rendered for a root allows reads of that root's `.pi` folder,
  `.lean-ctx.toml` and every `.env`, and its other entries are unchanged.
- **AC6 — Model B's suite without its copies.**
  - The full suite passes on the branch.
  - It also passes on a clone of the branch with `.pi/` and `.lean-ctx.toml` untracked and gitignored. The
    orchestrator prepares the clone, and VERIFY runs the client there.
- **AC7 — the surfaces** in §S7 state the new rule (reviewed, not tested).

## Non-goals

- Untracking Model B's own `.pi/` and `.lean-ctx.toml`, and the `AGENTS.md` SoL-Pi interim sentence: the chore after
  this CR (DN §D28).
- Re-rendering the hook wiring in an existing project, a dry run for `agents`, and recreating a clone's `.env`:
  `migrate`, CR-MDB-082, which will also apply the block.
- `crucible.toml`, the stack skills and the release workflow stay committed (R1).
- **A file inside `.pi` cannot be re-included.** Git cannot un-ignore a file inside an ignored directory, so a
  project that wants to commit `.pi/subagents.json` opts out of all of `.pi`.
- `.pi/sol-pi.json` is SoL-Pi's. It falls under `/.pi`, and Model B writes nothing into it.

## Cycles

| # | Label | Kind | Contents |
|---|---|---|---|
| 1 | The ignored block, the report and the opt-out (§S1–§S3, §S7's `.env` header) | red-green | see below |
| 2 | Worktrees link the ignored files; the policy reads them (§S4, §S5, §S7) | red-green | see below |
| 3 | Model B's suite without its tracked copies (§S6) | red-green | see below |
| 4 | VERIFY | verify | |

- **Cycle 1** changes these behaviour tests: `test_scaffold`'s CR-MDB-030 §S6 class and its `.gitignore` tests;
  `test_project_registry_schema`'s golden `.gitignore` and `.env`; `test_lean_ctx_project_config`'s init-commit
  test; `test_installer_correctness`' committed set; `test_claude_era_retirement`'s `.gitignore` test; and
  `test_stack_skills`' first-commit test (the stack skills stay committed).
- **Cycle 2** changes `test_pi_hook_runtime` §S6 (the worktree carry) and the policy tests.
- **Cycle 3** is a test-only migration: under PRD D6, a guard-only RED may have no failing test on the branch. Its
  RED evidence is the run on the untracked clone, before (the 13 classes failing) and after (none). GREEN confirms
  the branch.
