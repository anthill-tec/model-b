# CR-MDB-100 — Flow branches are made, merged and tagged only by the git flow commands, and a hook enforces it

**Status:** COMPLETED (plan 277, cycles 372–376; VERIFY 375 found F1–F5, all fixed by the user's ruling in FIX
cycle 376, with the hook's delete reason and the skill's fifth forbidden form, which F2 made false, fixed there too;
pre-merge gate 5030 tests, 12,726 results, 0 failed, 1 pending; empty `HOME` 5030 tests, 12 skips, the home left
empty; clean runner 4967 tests, 0 failed, 27 skips; coverage 7071/7654, 92.4%, a 0.06-point drop approved by the user;
merge approved by the user 2026-12-08). Filed 2026-11-08 as a seed by the user's rulings (PRD D6 amendment of 2026-11-08). Specified
2026-12-08 from the gap analysis, with the user's rulings R1–R4. Pre-review: ran — it adds a blocking hook, a
registry key and a requirement row, and is 8 points. Its P1–P16 are folded (2026-12-08); P5's rewrite form is
ruling R5.
**Type:** feature (skills, a blocking hook, a registry key, a requirement row)
**Priority:** P1 — release 1.0.0, wave 2 (user 2026-11-08; board-authoritative: read `queue`).
**Points:** 8 (re-scored at gap analysis: unchanged, user 2026-12-08).
**Depends on:** none (board-authoritative: read `queue`, not this line). CR-MDB-082 (`migrate`) builds on this
CR's key: it re-renders the hook wiring from it (ruling R1).
**Labels:** skills, hooks, git-flow, solo, registry, scaffold, requirements
**Design reference:** PRD D6 amendment of 2026-11-08 and its 2026-12-08 rulings; `hooks-src/schema.md`
(security-class hooks declare `fail_direction`); the `block-direct-*-test` hooks (CR-MDB-062, CR-MDB-066) as the
pattern; CR-MDB-118 (`WORKFLOW_ORCHESTRATOR`); CR-MDB-082 item 1 and item 5.

## Context

The user reports that projects keep failing to use the git flow commands in solo mode. Model B's text leaves the
gap open:

- `orchestration-common.md`'s only general rule is one line under Workflow gates: "Always use the proper
  git-flow / worktree commands; never hand-roll the merge dance."
- `git-workflow`'s Branch Rules say `git flow feature start <name>` creates a feature branch, but forbid no raw
  form (`git checkout -b feature/…`, `git merge` into develop, `git tag`).
- `orchestration-common.md` § Worktree isolation is written unconditionally ("Enter the worktree right after
  `start`"), although its MODE-MAP says a Solo orchestrator has no worktrees. It also says a main-tree feature
  branch "merges develop in by hand".
- `git-workflow` tells a mis-cut hotfix branch to be abandoned "with `git branch -D`", and so does
  `worktree-flow.py`'s abort message.

Nothing enforces the rule. The hook roster blocks raw test runners and writes outside a worktree, but nothing
covers git. ("NEVER commit directly to `develop`" gaining its chore and docs exceptions went to CR-MDB-113,
merged.)

### Measured at gap analysis and pre-review (2026-12-08)

- **git flow** is git-flow 1.12.3 (AVH Edition), at `/usr/bin/git-flow`.
  - `git flow <verb>` runs a `git-flow` executable. git looks in `git --exec-path` first, then `PATH`, so a stub
    first on `PATH` wins over `/usr/bin/git-flow`.
  - The installer's `path` probe, `shutil.which("git-flow")`, finds it.
- **Model B's own configuration:**
  - `gitflow.branch.master master`, `gitflow.branch.develop develop`;
  - prefixes `feature/`, `release/`, `hotfix/`, `support/`;
  - an empty `versiontag`;
  - **no `bugfix` prefix** (an older `git flow init`).
- **`git flow init -d`, run as `init`'s `_git` runs it, after `init`'s commit and `git checkout -b develop`:**
  - it exits 0 and makes **no new commit**;
  - it writes `master`, `develop`, `feature/`, `bugfix/`, `release/`, `hotfix/` and `support/`, and an empty
    `versiontag`;
  - it also writes an absolute `gitflow.path.hooks` into `.git/config`. That is local and harmless;
  - its prompts go to stdout, which `_git` captures;
  - in a repository whose first branch is `main`, it picks `main`.
- **The `--no-commit` repository** (`git init -b master`, HEAD on an unborn `develop`):
  - `git flow init -d` on it exits 0, making an empty "Initial commit" on `master` and `develop`. That would
    break `--no-commit`'s zero-commit promise if `init` ran it;
  - after the user's first commit on `develop`, `git flow init -d` exits 1: "Local branch 'master' does not
    exist". After `git branch master` it exits 0;
  - writing the `gitflow.*` keys by hand is not enough: git flow still says "Not a gitflow-enabled repo yet"
    while the production branch does not exist.
- **`init` today:**
  - it runs `git init -b master`, then its one commit, then `git checkout -b develop`, and never `git flow init`;
  - with `--no-commit` it leaves HEAD on an unborn `develop`.
- **Hooks are compiled at `init` only.** `modelb-axi agents` compiles none, not even the stack hooks, so
  `agents --stacks` leaves them as `init` compiled them. CR-MDB-082 item 1 already owns re-rendering the hook
  wiring (`migrate`), and its item 5 infers `ORCHESTRATION_MODE` for a project that lacks it.
- **The registry.**
  - CR-MDB-118 replaced the seed's `ORCHESTRATOR_LABEL` / `_orchestrator_label` with `WORKFLOW_ORCHESTRATOR`
    (derived by the rule `workflow_orchestrator` from the `init` input `mode` and `PROJECT_TOKEN`). `run_init`
    checks `--mode` with `_validate_mode`, and `_PLAN_REQUIRED_FLAGS` names `--mode`.
  - `resolve_registry` fills every ask key before any derive, so a derive input may be an ask key in any row
    order.
  - `init` prompts for no ask key: a missing flag is an error.
- **The four `block-direct-*` hooks** each carry their own command-position reader. It splits on `&&`, `||`,
  `;`, `|`, `&`, `(` and newlines outside quotes and heredoc bodies, and steps over wrappers (`VAR=value`, `env`,
  `timeout`, `nice`, `time`, `command`, the reserved words). It reads backquotes and `$(…)` as positions.
  They are self-contained by the schema's contract. `hooks.is_security_class` recognises a `block-` prefix, and
  ruff's `extend-include` covers `hooks-src/scripts/*`, so neither needs a change.
- **The Pi shim** maps `bash`, `ctx_shell` and a shell-language `ctx_execute` to the `bash` class. A hook
  instance with no `timeout` gets the shim's 60 s, and a `closed` hook killed by it blocks. SoL-Pi's `then_run`
  is not seen until CR-MDB-098 (wave 3).
- **What runs git without a tool call.** `worktree-flow.py` runs `git worktree add -b`, `git merge --no-ff` and
  `git branch -d` as subprocesses, and git flow runs its own merges and tags internally. No tool call carries
  them, so no hook sees them; the same holds for CI.

### The user's rulings (2026-12-08)

- **R1 — the hook wiring is re-rendered by `migrate` (CR-MDB-082), not by `agents`** (at gap analysis). CR-MDB-100
  adds the key; `init` writes it and the skills read it. CR-MDB-082 recomputes every hook, stack and mode alike,
  from `PROJECT_STACKS` and `ORCHESTRATION_MODE`. Model B's own `.pi/extensions` gets the new hook by a local
  chore.
- **R2 — not initialised: block** (at gap analysis). Where git flow is not initialised, the hook judges the
  flow-shaped forms against git flow's default names and blocks them, saying to run `git flow init` first. If
  git-flow is not on `PATH`, it says to install it.
- **R3 — a `git-flow` requirement row, and `init` initialises git flow** (at gap analysis). The installer probes
  `git-flow` and records it. `init` runs `git flow init -d` after its commit when git-flow is recorded present.
  With `--no-commit`, or git-flow absent, a Setup-section task says how to run it.
- **R4 — 8 points**, unchanged (at gap analysis).
- **R5 — rewriting develop or the production branch by hand is a forbidden form** (at pre-review, P5). This covers
  `git checkout -B`, `git switch -C`, `git branch -f|-M|-C` onto develop or a production branch: it is the merge
  by another name.

## Specification

### §S1 — The `block-raw-git-flow` hook

A new protocol script `hooks-src/scripts/block-raw-git-flow`: python3, stdlib only, self-contained, reading the
neutral payload on stdin. It exits 0 to allow, or 2 with `{"decision": "block", "reason": …}` to block. Its
docstring states what this section says.

1. **Where it applies.** It applies to a `bash`-class payload whose command runs `git`, in a directory inside a
   git work tree. It allows each of these:
   - a non-`bash` tool;
   - an empty or missing `cwd`;
   - an unreadable payload;
   - a command that does not tokenise;
   - `git` not on `PATH`;
   - a directory that is not in a work tree;
   - any `git` query the hook makes failing or timing out (each query has a 5-second timeout).

   Like the runner hooks, it is a deterrent: an exception from a `closed` hook would block every shell call.

   **Queries are lazy.** The hook runs no git query unless the command holds a forbidden-shaped invocation: a
   §S1.6 form judged before the branch and names are known. Queries are cached per work tree for the run.
2. **Command positions.** Positions are read exactly as the runner hooks read them: the separators, heredoc
   bodies, quotes, backquotes and `$(…)`, `$((…))`, the wrappers and the reserved words. A `git` invocation is the
   word `git` at a position, or a path ending `/git`. Before git's subcommand it may carry the global options:
   - `-C <dir>`, which is cumulative (`-C a -C b` is `a/b`);
   - `-c <name>=<value>`;
   - `--git-dir=…` and `--work-tree=…` (each in either form);
   - `--no-pager`, `-p` and `--paginate`.

   The subcommand is matched exactly, so `merge-base` and `merge-file` are not `merge`.
3. **Where each command runs.** The hook keeps a directory and, for each work tree (keyed by
   `git rev-parse --show-toplevel`), a branch.
   - **The directory** starts as the payload's `cwd`.
     - A literal `cd [-L|-P] [--] <dir>` moves it relative to the current directory, with `~` expanded.
     - `cd` with no argument, `cd -`, or an argument that is not literal (it holds `$`, a backquote or a glob)
       resets it to `cwd`.
     - `pushd` and `popd` are not followed.
     - A `cd` applies left to right wherever it sits: a subshell is not scoped (a known limit, §S1.10).
   - **One invocation's directory.** `git -C <dir>` and `env -C|--chdir <dir>` set the directory for that one
     invocation. That invocation's `--git-dir` and `--work-tree` are passed to the hook's queries for it.
   - **The branch** starts as `git symbolic-ref --short HEAD` in that work tree. A detached HEAD is on no branch;
     an unborn branch is on its name.
   - **What moves the branch:**
     - the creating forms of §S1.6.1 and §S1.6.2, to the new name;
     - `git checkout|switch [<flags>] <name>`, where `<name>` is a literal local branch
       (`git show-ref --verify --quiet refs/heads/<name>`) or a remote-tracking one git would check out by name,
       and nothing follows a `--`.
   - **What makes it unknown:** `-`, `@{-N}`, `--detach` or `-d`, or any other argument. An unknown branch is read
     as the work tree's current branch.
   - **A path checkout moves nothing:** `git checkout -- <path>`, `git checkout .` and
     `git checkout <branch> -- <path>`.
4. **git flow's names, per work tree.**
   - **Initialised:** `gitflow.branch.develop` is set. The hook reads from `git config`:
     - the production branch, `gitflow.branch.master`, or `master` and `main` when it is unset;
     - develop, `gitflow.branch.develop`;
     - the flow prefixes, `gitflow.prefix.{feature,bugfix,release,hotfix,support}`, each only where set and
       non-empty.
   - **Not initialised (ruling R2):** the defaults: develop `develop`; production `master` and `main`; prefixes
     `feature/`, `bugfix/`, `release/`, `hotfix/` and `support/`.
   - **A flow branch** is a name that starts with a flow prefix, after `refs/heads/` is stripped.
5. **Reading `git branch` and `git tag`.**
   - **List mode.**
     - `git branch` is in list mode with any of: `-l` or `--list`, `-a` or `--all`, `-r` or `--remotes`,
       `--contains`, `--no-contains`, `--merged`, `--no-merged`, `--points-at`.
     - `git tag` is in list mode with any of: `-l` or `--list`, `-n[<num>]`, `--contains`, `--no-contains`,
       `--merged`, `--no-merged`, `--points-at`.
     - In list mode a non-option word is a pattern, and the command is allowed.
   - **Option values.** These options take the next word as their value, or an attached `=value`, and a value is
     never a branch or tag name:
     - `--contains`, `--no-contains`, `--merged`, `--no-merged` and `--points-at`;
     - `-u` and `--set-upstream-to` (on `branch`);
     - `-m`, `-F` and `-u` (on `tag`, where `-u` is a signing key);
     - `--sort`, `--format`, `--column`, `--color` and `--cleanup` (in the `=` form only).
   - **Forms that create nothing:**
     - `git branch` with `--show-current`, `--unset-upstream`, `--edit-description`, or `-u`/`--set-upstream-to`;
     - `git tag -v` or `--verify <name>…`.
   - **Anything else is the creating form:**
     - `git branch [<flags>] <name> [<start>]`, whatever flags it carries (`-f`, `-v`, `--track`, `--format`, …);
     - `git tag [<flags>] <name> [<commit>]`.
6. **The forbidden forms.** Each blocks, and its reason names the git flow command to use, `<kind>` being the
   prefix's name. In each form an option's value may be:
   - the next word;
   - attached to a short option (`-bfeature/x`);
   - after `=` on a long one (`--create=feature/x`).

   Of `checkout`, `switch` and `worktree add`'s options, only those named here take a value, plus `--conflict`,
   `-U` and `--pathspec-from-file` (checkout and switch) and `--reason` (worktree). Every other option is a flag.
   1. **Making a flow branch:**
      - `git checkout -b|-B <flow>` or `--orphan <flow>`;
      - `git switch -c|-C|--create|--force-create|--orphan <flow>`;
      - `git branch`'s creating form (§S1.5) on a flow name;
      - `git branch -m|-M|-c|-C|--move|--copy [<old>] <flow>`;
      - `git worktree add … -b|-B <flow> …`.

      Use `git flow <kind> start <name>`. Checking out an existing or remote-tracking flow branch, including
      `git checkout <flow>` by name and `git checkout --track origin/<flow>`, makes no new flow branch and is
      allowed.
   2. **Merging on develop or the production branch:** `git merge …` while the branch where it runs is develop
      or a production branch.
      - **Allowed:** `git merge --abort`, `--continue` and `--quit`, so that a conflicted `git flow … finish`
        can be resolved.
      - **The reason says:**
        - finish the branch with `git flow <kind> finish`;
        - to bring a feature branch level with develop, merge develop into it while on the feature branch;
        - to bring develop level with its remote, use `git pull --ff-only`.
   3. **Rewriting develop or the production branch (ruling R5):** a branch-making or renaming form whose new name
      is develop or a production branch. That covers `git checkout -B`, `git switch -C|--force-create`,
      `git branch -f|--force`, `git branch -M|-C`, and `git branch -m|-c|--move|--copy` onto that name. The
      reason says the branch moves only through `git flow … finish` (and `git pull --ff-only` from its remote).
   4. **Tagging by hand:** `git tag`'s creating form (§S1.5), or `git tag -d|--delete`. Tags are made by
      `git flow release finish` or `git flow hotfix finish`.
   5. **Deleting a flow branch:** `git branch -d|-D|--delete <flow>…`. Use `git flow <kind> delete <name>`.
7. **Allowed** (not forbidden forms), among them:
   - every git command not named in §S1.6, including `git pull` (the known limit §S1.10 notes), `git rebase`,
     `git push` (with `--delete` too), `git commit` on develop, `git reset`, `git stash`, `git cherry-pick`,
     `git merge-base`, `git merge-file`, `git log` and `git describe`;
   - creating, renaming or deleting a branch that has no flow prefix and is not develop or a production branch,
     including `git branch master` (the `--no-commit` step of §S5.3);
   - `git -C <worktree> merge origin/develop` from a main tree on develop, since the merge runs on the worktree's
     branch.
8. **The messages for git flow's state.**
   - **Not initialised (ruling R2):** a forbidden form judged by the defaults blocks with "git flow is not
     initialised here: run `git flow init` first (`git flow init -d` takes its defaults when they match the
     repository's branches)".
   - **git-flow not installed:** whenever `git-flow` is not on `PATH`, initialised or not, the reason also says
     "git-flow is not installed: install it, then run the git flow command".
9. **The escape hatch.** The command text holding `ALLOW_RAW_GIT_FLOW=1` (or `=true`) is allowed, read as the
   runner hooks read `ALLOW_RAW_PYTHON`. The hook's own environment is not read, so no session-wide export
   switches it off. Every block reason names the escape hatch, "only with the user's approval": repairing a broken
   state, such as a branch left behind by a failed finish, may need it.
10. **Known limits** (allowed: the hook is a deterrent). The docstring and `git-workflow`'s section state them:
    - shell indirection: `sh -c` or `bash -c "…"`, `eval`, a heredoc fed to a shell, `xargs git …`,
      `exec`/`nohup`/`sudo git …`, and a script file;
    - git aliases (`-c alias.x=…`, or `alias.*` in the configuration);
    - `GIT_DIR=…` in the environment;
    - plumbing: `git update-ref`, `git fetch . <a>:<b>`, `git push . <a>:<b>`, `git stash branch`;
    - a merge through `git pull <remote> <flow branch>` on develop;
    - a `cd` inside a subshell, which is applied as if outside;
    - SoL-Pi's `then_run`, until CR-MDB-098.
11. **The reason's form** follows the runner hooks: a first line `⛔ BLOCKED: <what was run> …`, then the git flow
    command to use, then the escape hatch.

### §S2 — The hook is compiled into every project

1. `scaffold._hook_instances` emits, for every stack and both modes, one instance:
   `{"event": "pre-tool-use", "matcher": "bash", "command": "block-raw-git-flow", "tier": "core",
   "fail_direction": "closed"}`. It is placed after the stack guards, before the multi-mode guards. The table
   comment above the function says so.
2. `hooks-src/schema.md`'s security-class roster names `block-raw-git-flow`.
3. `init`'s hook-script check (`_check_hook_scripts`) and the installer's hook-script deploy take the new script
   like the others. Neither ruff's configuration nor the compiler changes.
4. **Re-rendering a governed project's hook wiring is CR-MDB-082's (ruling R1).** `agents` is unchanged.

### §S3 — The texts

Shipped texts name no project and no CR id. A runner is named in prose, never as a code span. No piped AXI
command.

1. **`git-workflow`, a new section "The git flow commands"** after Branch Rules:
   1. **Initialised first.** The orchestrator checks for `gitflow.branch.develop` with `git config` before any
      flow command or flow branch. When it is unset, the orchestrator runs `git flow init` first, naming the
      repository's production branch (`main` or `master`, as it has) and `develop`. `-d` takes git flow's
      defaults, and only when they match.
   2. **One command per moment**, as a table:

      | Moment | Command |
      |---|---|
      | start a CR | `git flow feature start <CR-id>-<slug>` |
      | bring the branch level with develop | merge develop into the feature branch, while on it; never a rebase |
      | bring develop level with its remote | `git pull --ff-only` |
      | finish | `git flow feature finish` |
      | abandon | `git flow feature delete` |
      | release | `git flow release start\|finish`, and `delete` to abandon |
      | hotfix | `git flow hotfix start\|finish`, and `delete` to abandon |

      In a multi-track project, a Track's CR uses `worktree-flow`'s verbs instead.
   3. **The forbidden raw forms**, §S1.6's five, named, with the hook that blocks them, its escape hatch and its
      known limits (§S1.10).
2. **`git-workflow`'s existing lines:**
   - Branch Rules' feature line names `git flow feature start <CR-id>-<slug>`, not `feature/cr-cf-XXX`.
   - The mis-cut hotfix branch is abandoned with `git flow hotfix delete X.Y.Z`, not `git branch -D`.
   - § Worktrees applies to a multi-track project.
   - The dispatched-agent NEVER list stays.
3. **`orchestration-common`:**
   - Workflow gates' line points to `git-workflow`'s section.
   - § Worktree isolation: its worktree bullets apply when `ORCHESTRATION_MODE` is `multi:<N>`, and a solo
     orchestrator works in the main tree, on the branch git flow creates.
     - **The worktree bullets:** the worktree tool, `start`/`finish`/`sync`, entering and exiting, the hands-off
       main tree, `.worktrees/` reads, the fresh worktree's dependencies.
     - **The universal bullets stay universal,** under a neutral heading if needed: readiness through `next`,
       never switching branches in a shared tree while an agent runs, scratch files in `/tmp`, no detached poll
       loops, keeping `Depends on:` current, allocating CR ids against HEAD.
   - "merges develop in by hand" names the merge: merge develop into the feature branch while on it.
   - § Close-out's merge step names the command: `git flow feature finish` (solo) or `worktree-flow.py finish`
     (multi). A one-commit feature is fast-forwarded by git flow, so `cr-close --commit` then takes that commit.
4. **Worktrees are multi-track only** wherever a text names `worktree-flow`, `modelb_worktree_enter` or the
   worktree write hook as the way a CR runs:
   - the bootstrap skill (the worktree re-entry and the `worktree-flow status` read);
   - the shutdown skill (the worktree finish steps);
   - `orchestration-track.md` (one line: it is the multi-track reference);
   - `orchestration-mainline.md` (the worktree contamination watch);
   - `sub-agent-procedure.md`;
   - the rust-stack and java-stack `references/orchestration.md` (`worktree-flow` as "parallel-CR isolation").

   Each says the step applies under `multi:<N>`, and what a solo orchestrator does instead (the main tree and
   git flow). The `.worktrees/<cr>` string stays wherever `contracts/worktree-layout.md` lists a consumer.
5. **The bootstrap skill's Step 0.5** reads `ORCHESTRATION_MODE` and loads the rules for it:
   - `solo`: COMMON and MAINLINE, no worktrees;
   - `multi:<N>`: the role's set.

   **A project with no key:**
   - a Track role, or a `WORKFLOW_ORCHESTRATOR` starting `track`, is multi;
   - otherwise the key is read as solo when `WORKFLOW_ORCHESTRATOR` starts `vidushi-`, and as multi when it
     starts `Mainline-`.

   The skill says `migrate` writes the key.
6. **`worktree-flow.py`'s abort messages** (`cmd_abort`), which today say to delete the branch with
   `git branch -D`, name `worktree-flow.py abort --cr <cr> --delete-branch` instead. The new hook would block
   their advice.
7. **`docs/install-guide.md`** names `git-flow` where it lists the requirement rows: the prerequisites list (in
   the rows' order), the warnings table (the row's absent effect), and the pre-flight example if it lists path
   tools. The `worktree` row and its text are unchanged.

### §S4 — The orchestration mode is a registry key

1. **A schema row `ORCHESTRATION_MODE`** in `project_schema.toml`, placed before `WORKFLOW_ORCHESTRATOR`:
   - description: the orchestration mode, `solo` or `multi:<N>` (N Tracks);
   - `required = true`;
   - `file = ".env"`;
   - `scope = "root+sub"`;
   - `source = "ask"`, `flag = "--mode"`;
   - `validate = "orchestration_mode"`;
   - `readers`: the bootstrap skill (Step 0.5), `orchestration-common` (§ Worktree isolation), the shutdown
     skill, `modelb-axi init` (the hooks and `AGENTS.md`), and `modelb-axi migrate` (the hook wiring).
2. **One check, one name:**
   - `_validate_mode` becomes the `VALIDATE_RULES` entry `orchestration_mode`, raising
     `ValueError("must be solo or multi:<N>")`, and its separate call in `run_init` goes;
   - `("mode", "--mode")` leaves `_PLAN_REQUIRED_FLAGS`, so a missing `--mode` is named once;
   - `init` still checks the value before any write.
3. **`WORKFLOW_ORCHESTRATOR`'s inputs** become `["ORCHESTRATION_MODE", "PROJECT_TOKEN"]`, with unchanged values.
   `mode` leaves `DERIVE_INIT_INPUTS` when nothing else names it. `project_schema.toml`'s header comment stops
   giving `mode` as its example of an `init` input.
4. **`init` writes it** from `--mode`, through the schema like every ask key. The `.env` `init` renders gains the
   line in the schema's order. The scaffolded `AGENTS.md`'s line becomes: "Orchestrator: `WORKFLOW_ORCHESTRATOR`
   in `.env` is `<x>`; mode: `ORCHESTRATION_MODE` in `.env` is `<m>` (mode-aware — solo `vidushi-<token>`, multi
   `Mainline-<token>`; a Track sets `track<N>-<token>` at launch)."
5. **The gates** that read the schema take the new name: `test_project_registry_schema`'s `SCHEMA_KEYS` and
   ask-flag table. `NOT_REGISTRY_KEYS` gains `ALLOW_RAW_GIT_FLOW` (the hook's per-command escape hatch). Model
   B's `AGENTS.md` and the `model-b` skill's registry list name the key where they list the keys.

### §S5 — A `git-flow` requirement, and `init` initialises git flow

1. **A requirement row in `modelb_axi/requirements.py`,** placed after `gh` and before `jq` (both `gh` and it
   serve the git-workflow skill):
   - `id = "git-flow"`;
   - tier 2;
   - provider "the git-flow (AVH Edition) project";
   - `policy = "recommended"`;
   - `scope = "always"`;
   - `probe = "path"`;
   - `asset_families = ("git-workflow skill", "the block-raw-git-flow hook")`;
   - an `absent_effect` saying the flow commands, and so every flow branch, are unavailable, and the hook blocks
     the raw forms;
   - a `remediation` to install git-flow with the OS package manager.

   The installer probes and records it like `gh`. Every `init` of an installation that did not record it gains a
   capability-contract line for it, as for `gh`.
2. **`init`, after its one commit and `git checkout -b develop`** (not under `--no-commit`), runs
   `git flow init -d` in the new repository, when the installation recorded git-flow present. The defaults then
   match (`master`, `develop`).
   - **On failure** the error names the command and the remedy (run `git flow init -d` in the target), and `init`
     exits as for any other git failure. The committed tree stays.
   - **`--dry-run`** runs nothing.
3. **Otherwise** the Setup section gains a task, placed after the direnv task and before the Sandesh task:
   - **with git-flow recorded present and `--no-commit`:** before your first commit, run `git flow init -d`. It
     makes an empty initial commit on `master` and `develop`; then commit the scaffold on `develop`. If you have
     already committed, run `git branch master` first;
   - **with git-flow recorded absent or unrecorded:** install it (the row's remediation), then run
     `git flow init -d`. Under `--no-commit` the task gives both steps.
4. **Tests run hermetically.** They use `tests/_helpers.py`'s `tool_bin_dir` and `tool_env`, which exclude the
   host's global and system git configuration. `PATH` holds a `git` link, plus a stub `git-flow` that logs its
   arguments where a case needs it, so no real git-flow is needed on a clean runner.

### §S6 — Model B's own repository

1. **Model B's `AGENTS.md`:**
   - its Workflow Rules say Model B is solo: its CRs run in the main tree with the git flow commands, and its
     `.env` holds `ORCHESTRATION_MODE=solo`;
   - its hook-script count goes from 8 to 9 (the Key Directories row);
   - its test-module count goes from 115 to 116, in both places it is stated.
2. **After the merge, by local chores** (not committed; machine-specific files):
   - `ORCHESTRATION_MODE=solo` is added to Model B's `.env`;
   - `block-raw-git-flow` is compiled into Model B's `.pi/extensions/`, rendered in a sandbox through
     `hooks.compile_wiring` and copied in.

### §S7 — Tests

1. **Behaviour** (AC1, AC2), in one new module, `tests/test_git_flow_hook.py`. A new feature gets its own module;
   `test_runner_hooks` is the runner hooks'.
   - **The module count.** `AGENTS.md`'s count moves from 115 to 116 in the GREEN that makes the module pass.
     RED's commit fails `test_suite_hygiene`'s count check along with the new tests.
   - **The setup.** The script runs as a subprocess with a neutral payload, under `tool_env` (§S5.4), against a
     temporary git repository made with `git init`, a commit, `develop`, flow branches, and a second repository
     for `-C` and `cd`.
   - **Initialisation** is set with `git config`, so no git-flow is needed. `PATH` holds a stub `git-flow`, or
     none, for §S1.8's two messages.
   - **Blocked cases:**
     - every §S1.6 form, with the command its reason names, including the attached-value and `--orphan` forms
       and R5's rewrite forms;
     - a compound command (`&&`, `;`, a pipe);
     - `$(git merge …)`;
     - `cd <dir> &&` and `git -C <dir>` into the second repository;
     - a wrapper assignment (`GIT_MERGE_AUTOEDIT=no git merge …`) on develop;
     - a checkout to develop earlier in the same command;
     - the configured prefixes read, not assumed: a project with no `bugfix` prefix, and one with a custom
       feature prefix;
     - not initialised, with git-flow present and absent;
     - git-flow absent in an initialised repository.
   - **Allowed cases:**
     - every §S1.7 form, including `git merge-base`, `git branch master` and `git -C <worktree> merge`;
     - a heredoc whose body names `git merge`;
     - merging develop into a feature branch (`GIT_MERGE_AUTOEDIT=no git merge -q origin/develop`);
     - `GIT_MERGE_AUTOEDIT=no git flow feature finish`;
     - `git merge --abort`;
     - a path checkout of develop (`git checkout develop -- f`) followed by a merge on a feature branch;
     - the list and verify forms: `git branch --list 'feature/*'`, `git branch -a`, `git branch -vv`,
       `git branch --show-current`, `git tag`, `git tag -l 'v*'`, `git tag --points-at HEAD`, `git tag -v v1`;
     - checking out an existing flow branch;
     - a branch with no flow prefix;
     - no repository;
     - no `git` on `PATH`;
     - a non-`bash` tool;
     - an unreadable payload;
     - `ALLOW_RAW_GIT_FLOW=1`.
   - **Laziness:** a command with no forbidden-shaped invocation runs no git query. A stub `git` logging its calls
     proves it.
   - **The Pi runtime test** (`test_pi_hook_runtime`) runs the compiled wiring for the new hook as it does for
     the runner hooks: one block and one allow through the shim.
2. **Data checks of the system's own output are asserted exactly** (PRD D6, 2026-12-08), updated in place with
   the new values:

   | Module | What changes |
   |---|---|
   | `test_scaffold` | the `_hook_instances` sets, the `hooks/instances` files, the rendered `AGENTS.md` and `.env` |
   | `test_installer_correctness`, `test_init_hook_script_check`, `test_hooks_compiler`, `test_pi_worktree_isolation` | the wiring file sets |
   | `test_installer_assets` | the deployed script list |
   | `test_project_registry_schema` | the `.env` renders, `SCHEMA_KEYS`, the ask-flag table, `NOT_REGISTRY_KEYS`, the restated `AGENTS.md` line |
   | `test_init_tool_verdicts` | `ALWAYS_TIER2_IDS` and the `tools` map |
   | `test_project_setup_section`, `test_project_tools_setup` | the Setup section and capability-contract renders |
   | `test_harness_capability_contract` | `_ROW_ORDER`, the path-probed rows, `PathToolsRecordAndWarnTest` |
   | `test_install_guide` | its checks read the rows live; the guide gains the row |
   | `test_worktree_flow` | the abort message (§S3.6) |
   | new, in the same modules | `init`'s `git flow init -d` call through the stub (called once, after the commit, in the target, when recorded present; not called under `--no-commit`, when absent or unrecorded, or under `--dry-run`); the failure error; the Setup task's variants, present exactly when §S5.3 says |

3. **Censuses of the repository and the test tree** (guards, updated in place and kept for the prune chore):
   - `test_hooks`: `ALL_SCRIPT_NAMES`, `IMPORTED_SCRIPT_NAMES` and their sibling list; the schema-roster check
     (six block scripts become seven); the `AGENTS.md` hook-script count (8 becomes 9);
   - `test_suite_hygiene`: the module count (115 becomes 116).
4. **Prose pins on the changed texts are removed, not rewritten,** where the new text breaks them (PRD D6,
   2026-12-06), each with a `# MIGRATED at CR-MDB-100` note. The candidates are in:
   - `test_worktree_isolation_text` (`SubAgentProcedureEnforcementTest`, `OrchestrationWorktreeToolsTest`);
   - `test_bootstrap_shutdown_registry`;
   - `test_worktree_layout_and_bundles`;
   - `test_gap_analysis_reach_and_pre_review`;
   - `test_agent_definition_rules` (`GIT_WORKFLOW_REL`).

   Most survive an added "multi-track only" qualifier. `WorktreeLayoutContractToolsTest` keeps counting the
   contract's consumers. The texts of §S3 are reviewed, not tested.
5. Helpers more than one module needs go in `tests/_helpers.py`.

### §S8 — The cycles

Each GREEN carries the censuses and texts its own change makes false, so the suite is green at each cycle's end.

1. **"The git flow hook (§S1, §S2)":** red-green. Its GREEN also updates `AGENTS.md`'s hook-script count
   (8 to 9) and module count (115 to 116).
2. **"The orchestration mode key and init's git flow (§S4, §S5)":** red-green. Its GREEN also updates the
   install guide (§S3.7), whose checks read the requirement rows live.
3. **"The git flow texts (§S3, §S6)":** red-green.
   - Its RED fails on `worktree-flow.py`'s abort message (§S3.6), which is the tool's output and so asserted
     exactly.
   - It also removes the prose pins the new texts break.
   - The rest of its GREEN is the texts, which are reviewed, not tested.
4. **VERIFY.**

## Acceptance criteria

- **AC1 (§S1):**
  - The hook blocks each §S1.6 form and allows each §S1.7 form and every list or verify form.
  - It reads git flow's names from the repository's configuration, and the defaults when it is not initialised,
    with §S1.8's messages.
  - It follows `cd`, `-C` and an in-command checkout, and queries git only for a forbidden-shaped command.
  - It allows when there is no repository, no git, or a non-shell tool, and under `ALLOW_RAW_GIT_FLOW=1`.
- **AC2 (§S2):** every project `init` scaffolds compiles `block-raw-git-flow` as a `closed` `pre-tool-use` `bash`
  hook, whatever its stacks and mode, and the Pi wiring blocks through the shim. `schema.md`'s roster names it.
- **AC3 (§S4):** `init` writes `ORCHESTRATION_MODE` from `--mode`, checked by the one rule and named once when
  missing. `WORKFLOW_ORCHESTRATOR` derives from it with unchanged values.
- **AC4 (§S5):** the installer records `git-flow`. `init` runs `git flow init -d` after its commit when it is
  recorded present, and writes §S5.3's task otherwise; `--no-commit` still makes no commit.
- **AC5 (§S3, §S6):** reviewed, not tested:
  - the texts give the git flow commands, the init check, the forbidden forms and the known limits;
  - worktrees are multi-track only;
  - bootstrap's Step 0.5 reads the key;
  - Model B's `AGENTS.md` says it is solo.

  `worktree-flow.py`'s abort message names its own verb, and that is tested.
- **AC6 (§S7):**
  - The pins of §S7.4 are removed with their notes.
  - The data checks and censuses are exact with the new values.
  - `ruff check` and `python3 generator/build.py --check` are clean.
  - The suite is green.

## Non-goals

- **`agents` or `migrate` re-rendering hooks** (ruling R1: CR-MDB-082).
- **The known limits of §S1.10,** `then_run` among them, until CR-MDB-098.
- **Git run outside a tool call:** `worktree-flow.py`'s subprocesses, git flow's own git calls, git hooks, CI.
- **Forms neither item 3 nor ruling R5 names:** `git push --delete`, `git pull`, `git rebase`, `git reset` and
  commits on develop.
- **Prompting for `--mode`:** `init` asks no key interactively; `--mode` stays a required flag.
- **Rewording the `worktree` requirement row.**
- **Projects other than the one being worked on:** the root `roundhouse` repository and the other layers are not
  Model B projects.
