# CR-MDB-100 — Flow branches are made, merged and tagged only by the git flow commands, and a hook enforces it

**Status:** PENDING. Filed 2026-11-08 as a seed by the user's rulings (PRD D6 amendment of 2026-11-08). Specified
2026-12-08 from the gap analysis, with the user's rulings R1–R4. Pre-review: due — it adds a blocking hook, a
registry key and a requirement row, and is 8 points.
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
- `git-workflow` tells a mis-cut hotfix branch to be abandoned "with `git branch -D`".

Nothing enforces the rule. The hook roster blocks raw test runners and writes outside a worktree, but nothing
covers git. ("NEVER commit directly to `develop`" gaining its chore and docs exceptions went to CR-MDB-113,
merged.)

### Measured at gap analysis (2026-12-08)

- **git flow** is git-flow 1.12.3 (AVH Edition), at `/usr/bin/git-flow`. `git flow <verb>` runs the `git-flow`
  executable found on `PATH`.
- **Model B's own configuration:**
  - `gitflow.branch.master master`, `gitflow.branch.develop develop`;
  - prefixes `feature/`, `release/`, `hotfix/`, `support/`;
  - an empty `versiontag`;
  - **no `bugfix` prefix** (an older `git flow init`).
- **`git flow init -d`:**
  - After `init`'s commit (`master` and `develop` exist): exit 0 and **no new commit**. The defaults it writes
    are `master`, `develop`, `feature/`, `bugfix/`, `release/`, `hotfix/`, `support/` and an empty
    `versiontag`.
  - In a repository whose first branch is `main`: it picks `main`.
  - **On the unborn repository `init --no-commit` leaves: it creates an "Initial commit".** That breaks
    `--no-commit`'s zero-commit promise.
- **The `gitflow.*` keys written by hand on an unborn repository are not enough.** `git flow feature start` still
  says "Not a gitflow-enabled repo yet", even after a first commit on `develop`, while the production branch does
  not exist.
- **`init` today:**
  - it runs `git init -b master`, then its one commit, then `git checkout -b develop`, and never `git flow init`;
  - with `--no-commit` it leaves HEAD on an unborn `develop`.
- **`modelb-axi agents` compiles no hooks** (not even the stack hooks, so `agents --stacks` leaves them as
  `init` compiled them). CR-MDB-082 item 1 already owns re-rendering the hook wiring (`migrate`), and its item 5
  infers `ORCHESTRATION_MODE` for a project that lacks it.
- **The registry.** CR-MDB-118 replaced the seed's `ORCHESTRATOR_LABEL` / `_orchestrator_label` with
  `WORKFLOW_ORCHESTRATOR`. That key has `source = "derive"`, rule `workflow_orchestrator`, inputs
  `["mode", "PROJECT_TOKEN"]`, and is checked by `_validate_mode`. `init` prompts for no ask key: a missing flag
  is an error ("every setup query has a flag").
- **The four `block-direct-*` hooks** each carry their own compound-command reader. It splits on `&&`, `||`,
  `;`, `|`, `&`, `(` and newlines outside quotes and heredoc bodies, steps over wrappers (`VAR=value`, `env`,
  `timeout`, `nice`, `time`, `command`, the reserved words) and reads backquote substitutions. They are
  self-contained by the schema's contract. `hooks.is_security_class` recognises a `block-` prefix, so the
  compiler needs no change.
- **The Pi shim** maps `bash`, `ctx_shell` and a shell-language `ctx_execute` to the `bash` class. SoL-Pi's
  `then_run` is not seen until CR-MDB-098 (wave 3).
- **What runs git without a tool call.** `worktree-flow.py` runs `git worktree add -b`, `git merge --no-ff` and
  `git branch -d` as subprocesses, and git flow runs its own merges and tags internally. No tool call carries
  them, so no hook sees them; the same holds for CI.

### The user's rulings (2026-12-08, at gap analysis)

- **R1 — the hook wiring is re-rendered by `migrate` (CR-MDB-082), not by `agents`.** CR-MDB-100 adds the key;
  `init` writes it and the skills read it. CR-MDB-082 recomputes every hook, stack and mode alike, from
  `PROJECT_STACKS` and `ORCHESTRATION_MODE`. Model B's own `.pi/extensions` gets the new hook by a local chore.
- **R2 — not initialised: block.** Where git flow is not initialised, the hook judges the flow-shaped forms
  against git flow's default names and blocks them, saying to run `git flow init` first. If git-flow is not on
  `PATH`, it says to install it.
- **R3 — a `git-flow` requirement row, and `init` initialises git flow.** The installer probes `git-flow` and
  records it. `init` runs `git flow init -d` after its commit when git-flow is recorded present. With
  `--no-commit`, or git-flow absent, a Setup-section task says to run it.
- **R4 — 8 points**, unchanged.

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
2. **Command positions.** Positions are read exactly as the runner hooks read them: the separators, heredoc
   bodies, quotes, backquotes, `$((…))`, the wrappers and the reserved words. A `git` invocation is the word
   `git` at a position, or a path ending `/git`. Before git's subcommand it may carry the global options:
   - `-C <dir>`;
   - `-c <name>=<value>`;
   - `--git-dir=…` and `--work-tree=…` (each in either form);
   - `--no-pager`, `-p` and `--paginate`.
3. **Where each command runs.** The hook keeps, through the command from left to right:
   - **a directory.** It starts as the payload's `cwd`. A `cd <dir>` at a position moves it, relative to the
     current one; a `cd` with no argument or a `-` leaves it unknown, and an unknown directory is read as the
     `cwd`. A `git -C <dir>` applies to that one invocation only.
   - **a branch per directory.** It starts as `git symbolic-ref --short HEAD` in that directory. A detached HEAD
     is on no branch. An unborn branch is on its name.
   - **branch moves.** A `git checkout <name>` or `git switch <name>` moves that directory's branch to `<name>`,
     and so do the creating forms. An argument that is not a literal word (it holds `$`, a backquote or a glob)
     leaves the branch as it was.
4. **git flow's names, per directory.**
   - **Initialised:** `gitflow.branch.develop` is set. The hook reads from `git config`:
     - the production branch, `gitflow.branch.master`;
     - develop, `gitflow.branch.develop`;
     - the flow prefixes, `gitflow.prefix.{feature,bugfix,release,hotfix,support}`, each only where set and
       non-empty.
   - **Not initialised (ruling R2):** the defaults: develop `develop`; production `master` and `main`; prefixes
     `feature/`, `bugfix/`, `release/`, `hotfix/` and `support/`.
   - **A flow branch** is a name that starts with a flow prefix, after `refs/heads/` is stripped.
5. **The forbidden forms.** Each blocks, and its reason names the git flow command to use, `<kind>` being the
   prefix's name:
   1. **Making a flow branch:**
      - `git checkout -b|-B <flow branch>`;
      - `git switch -c|-C|--create|--force-create <flow branch>`;
      - `git branch <flow branch> [<start>]`;
      - `git branch -m|-M|-c|-C [<old>] <flow branch>` (a rename or copy onto a flow name);
      - `git worktree add -b|-B <flow branch> …`.

      Use `git flow <kind> start <name>`.
   2. **Merging on develop or the production branch:** `git merge …` while the branch where it runs is develop
      or a production branch.
      - **Allowed:** `git merge --abort`, `--continue` and `--quit`, so that a conflicted `git flow … finish`
        can be resolved.
      - **The reason says:** finish the branch with `git flow <kind> finish`; to bring a feature branch level
        with develop, merge develop into it while on the feature branch.
   3. **Tagging by hand:** `git tag` with any of:
      - a tag-name argument;
      - `-a`, `-s`, `-u <key>`, `-f`, `-m <msg>`, `-F <file>`, `-e`;
      - `-d` or `--delete`.

      **Allowed:** `git tag` with no argument, or only `-l`/`--list` (with or without a pattern), `-n[<num>]`,
      `-v`/`--verify`, `--contains`, `--no-contains`, `--points-at`, `--merged`, `--no-merged`, `--sort`,
      `--format`, `--column`, `--no-column`, `-i` and `--ignore-case`.

      The reason says: tags are made by `git flow release finish` or `git flow hotfix finish`.
   4. **Deleting a flow branch:** `git branch -d|-D|--delete <flow branch>…`. Use `git flow <kind> delete
      <name>`.
6. **Allowed** (not forbidden forms):
   - creating, renaming or deleting a branch with no flow prefix;
   - every git command not named in §S1.5, including `git pull`, `git rebase`, `git push` (with
     `--delete`), `git commit` on develop, `git reset` and `git cherry-pick`.
7. **Not initialised (ruling R2).** A forbidden form judged by the defaults blocks with the reason "git flow is
   not initialised here: run `git flow init` first (`git flow init -d` takes its defaults when they match the
   repository's branches)". When `git-flow` is not on `PATH`, the reason says "git-flow is not installed: install
   it, then run `git flow init`".
8. **The escape hatch.** A command whose wrapper assignments, or the environment, set `ALLOW_RAW_GIT_FLOW=1` is
   allowed, as `ALLOW_RAW_PYTHON=1` is for the runner hook. Every block reason names it, "only with the user's
   approval": repairing a broken state, such as a branch left behind by a failed finish, may need it.
9. **The reason's form** follows the runner hooks: a first line `⛔ BLOCKED: <what was run> …`, then the git flow
   command to use, then the escape hatch.

### §S2 — The hook is compiled into every project

1. `scaffold._hook_instances` emits, for every stack and both modes, one instance:
   `{"event": "pre-tool-use", "matcher": "bash", "command": "block-raw-git-flow", "tier": "core",
   "fail_direction": "closed"}`. It is placed after the stack guards, before the multi-mode guards. The table
   comment above the function says so.
2. `hooks-src/schema.md`'s security-class roster names `block-raw-git-flow`.
3. `init`'s hook-script check (`_check_hook_scripts`) and the installer's hook-script deploy take the new script
   like the others. It is extensionless, so `pyproject.toml`'s ruff `extend-include` covers it if it lists the
   hook scripts by glob; if it lists them by name, the new name is added.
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
      | finish | `git flow feature finish` |
      | abandon | `git flow feature delete` |
      | release | `git flow release start\|finish`, and `delete` to abandon |
      | hotfix | `git flow hotfix start\|finish`, and `delete` to abandon |

      In a multi-track project, a Track's CR uses `worktree-flow`'s verbs instead.
   3. **The forbidden raw forms**, §S1.5's four, named, with the hook that blocks them and its escape hatch.
2. **`git-workflow`'s existing lines:**
   - Branch Rules' feature line names `git flow feature start <CR-id>-<slug>`, not `feature/cr-cf-XXX`.
   - The mis-cut hotfix branch is abandoned with `git flow hotfix delete X.Y.Z`, not `git branch -D`.
   - § Worktrees applies to a multi-track project.
   - The dispatched-agent NEVER list stays.
3. **`orchestration-common`:**
   - Workflow gates' line points to `git-workflow`'s section.
   - § Worktree isolation opens with when it applies: `ORCHESTRATION_MODE` is `multi:<N>`. A solo orchestrator
     works in the main tree, on the branch git flow creates.
   - "merges develop in by hand" names the merge: merge develop into the feature branch while on it.
4. **Worktrees are multi-track only** wherever a text names `worktree-flow`, `modelb_worktree_enter` or the
   worktree write hook as the way a CR runs:
   - the bootstrap skill (the worktree re-entry and the `worktree-flow status` read);
   - the shutdown skill (the worktree finish steps);
   - `orchestration-track.md` (one line: it is the multi-track reference);
   - `orchestration-mainline.md` (the worktree contamination watch);
   - `sub-agent-procedure.md`;
   - the rust-stack and java-stack `references/orchestration.md` (`worktree-flow` as "parallel-CR isolation").

   Each says the step applies under `multi:<N>`, and what a solo orchestrator does instead (the main tree and
   git flow).
5. **The bootstrap skill's Step 0.5** reads `ORCHESTRATION_MODE` and loads the rules for it:
   - `solo`: COMMON and MAINLINE, no worktrees;
   - `multi:<N>`: the role's set.

   A project with no key is read as solo when `WORKFLOW_ORCHESTRATOR` starts `vidushi-`, and as multi when it
   starts `Mainline-`. The skill says `migrate` writes the key.

### §S4 — The orchestration mode is a registry key

1. **A schema row `ORCHESTRATION_MODE`** in `project_schema.toml`, placed before `WORKFLOW_ORCHESTRATOR`:
   - description: the orchestration mode, `solo` or `multi:<N>` (N Tracks);
   - `required = true`;
   - `file = ".env"`;
   - `scope = "root+sub"`;
   - `source = "ask"`, `flag = "--mode"`;
   - `validate = "orchestration_mode"`, a new `VALIDATE_RULES` entry holding `_validate_mode`'s rule. That rule
     stays the one check: `init` validates `--mode` through it, before any write;
   - `readers`: the bootstrap skill (Step 0.5), `orchestration-common` (§ Worktree isolation), the shutdown
     skill, `modelb-axi init` (the hooks and `AGENTS.md`), and `modelb-axi migrate` (the hook wiring).
2. **`WORKFLOW_ORCHESTRATOR`'s inputs** become `["ORCHESTRATION_MODE", "PROJECT_TOKEN"]`. Its values are
   unchanged.
3. **`init` writes it** from `--mode`, through the schema like every ask key. The scaffolded `AGENTS.md`'s
   "(mode: …)" line names the key. The `.env` `init` renders gains the line in the schema's order. The exact
   rendered files are asserted, and change in place.
4. **The gates** that read the schema take the new name: the registry-schema stale-name and `NOT_REGISTRY_KEYS`
   checks, and the upper-case allowlist. Model B's `AGENTS.md` and the registry list in the `model-b` skill name
   it where they list the keys.

### §S5 — A `git-flow` requirement, and `init` initialises git flow

1. **A requirement row in `modelb_axi/requirements.py`:**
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

   The installer probes and records it like `gh`.
2. **`init`, after its one commit** (not under `--no-commit`), runs `git flow init -d` in the new repository,
   when the installation recorded git-flow present. It runs after `git checkout -b develop`, so the defaults match
   (`master`, `develop`). A failing `git flow init -d` is an error naming the command, and `init` exits as for any
   other git failure. `--dry-run` runs nothing.
3. **Otherwise** — `--no-commit`, or git-flow recorded absent or unrecorded — the Setup section gains a task:
   run `git flow init` once the first commit exists, naming the production branch and develop. Under
   `--no-commit` the task says why: git flow's init would make a commit.
4. **Tests run hermetically.** A stub `git-flow` on the sandbox `PATH` logs its arguments, and `git flow` finds
   it, so no real git-flow is needed on a clean runner.

### §S6 — Model B's own repository

1. Model B's `AGENTS.md` Workflow Rules say Model B is solo: its CRs run in the main tree with the git flow
   commands, and its `.env` holds `ORCHESTRATION_MODE=solo`.
2. **After the merge, by local chores** (not committed; machine-specific files):
   - `ORCHESTRATION_MODE=solo` is added to Model B's `.env`;
   - `block-raw-git-flow` is compiled into Model B's `.pi/extensions/`, rendered in a sandbox through
     `hooks.compile_wiring` and copied in.

### §S7 — Tests

1. **Behaviour** (AC1, AC2), in one new module, `tests/test_git_flow_hook.py`. `AGENTS.md`'s module count goes
   from 115 to 116, in the GREEN that makes it pass.
   - **The setup.** The script runs as a subprocess with a neutral payload, against a temporary git repository
     made with `git init`, a commit, and `develop` and flow branches.
   - **Initialisation** is set with `git config`, so no git-flow is needed. `PATH` holds a stub `git-flow`, or
     none, for §S1.7's two messages.
   - **Cases:**
     - every §S1.5 form blocked, with the command its reason names;
     - every §S1.6 and §S1.5 allowed form allowed;
     - a compound command (`&&`, `;`, a pipe, a heredoc whose body names `git merge`);
     - `cd <dir> &&` and `git -C <dir>` into a second repository;
     - a wrapper assignment (`GIT_MERGE_AUTOEDIT=no git merge …`);
     - a checkout to develop earlier in the same command;
     - merging develop into a feature branch;
     - `merge --abort`;
     - tag listing;
     - a non-flow branch;
     - the configured prefixes read, not assumed (a project with no `bugfix` prefix, and one with a custom
       feature prefix);
     - not initialised, with git-flow present and absent;
     - no repository;
     - no `git` on `PATH`;
     - a non-`bash` tool;
     - an unreadable payload;
     - `ALLOW_RAW_GIT_FLOW=1`.
   - **The Pi runtime test** (`test_pi_hook_runtime`) runs the compiled wiring for the new hook as it does for
     the runner hooks: one block and one allow through the shim.
2. **Data checks of the system's own output are asserted exactly** (PRD D6, 2026-12-08), with the new values:
   - the hook set `_hook_instances` emits, per stack and mode, and the `hooks/instances/*.toml` and wiring files
     `init` writes;
   - the `.env` `init` renders, with `ORCHESTRATION_MODE`;
   - the requirement roster and its recorded verdicts;
   - `init`'s `git flow init -d` call through the stub: called once, after the commit, in the target, when
     recorded present; not called under `--no-commit`, when absent, or under `--dry-run`;
   - the Setup task present exactly when it is not called.
3. **Prose pins on the changed texts are removed, not rewritten** (PRD D6, 2026-12-06), each with a
   `# MIGRATED at CR-MDB-100` note. The texts of §S3 are reviewed, not tested. A pin of a removed sentence ("by
   hand", `git branch -D`, an unconditional worktree step) goes. A guard over Model B's own tracked files is
   updated in place.
4. Helpers more than one module needs go in `tests/_helpers.py`.

## Acceptance criteria

- **AC1 (§S1):** the hook blocks each §S1.5 form and allows each allowed form. It reads git flow's names from
  the repository's configuration, and the defaults when not initialised, with §S1.7's messages. It follows `cd`,
  `-C` and an in-command checkout. It allows when there is no repository, no git, or a non-shell tool, and under
  `ALLOW_RAW_GIT_FLOW=1`.
- **AC2 (§S2):** every project `init` scaffolds compiles `block-raw-git-flow` as a `closed` `pre-tool-use` `bash`
  hook, whatever its stacks and mode, and the Pi wiring blocks through the shim. `schema.md`'s roster names it.
- **AC3 (§S4):** `init` writes `ORCHESTRATION_MODE` from `--mode`, validated by the one rule, and
  `WORKFLOW_ORCHESTRATOR` derives from it with unchanged values.
- **AC4 (§S5):** the installer records `git-flow`. `init` runs `git flow init -d` after its commit when it is
  recorded present, and writes the Setup task otherwise; `--no-commit` still makes no commit.
- **AC5 (§S3, §S6):** the texts give the git flow commands, the init check, the forbidden forms, and worktrees as
  multi-track only; bootstrap's Step 0.5 reads the key; Model B's `AGENTS.md` says it is solo (reviewed, not
  tested).
- **AC6 (§S7):**
  - The pins of §S7.3 are removed with their notes.
  - The data checks are exact with the new values.
  - `ruff check` and `python3 generator/build.py --check` are clean.
  - The suite is green.

## Non-goals

- **`agents` or `migrate` re-rendering hooks** (ruling R1: CR-MDB-082).
- **`then_run`:** a raw form run through SoL-Pi's `then_run` passes unseen until CR-MDB-098 makes the hooks read
  it.
- **Git run outside a tool call:** `worktree-flow.py`'s subprocesses, git flow's own git calls, git hooks, CI.
- **Forms item 3 does not name:** `git push --delete`, `git pull`, `git rebase`, `git reset` and commits on
  develop.
- **Prompting for `--mode`:** `init` asks no key interactively; `--mode` stays a required flag.
- **Projects other than the one being worked on:** the root `roundhouse` repository and the other layers are not
  Model B projects.
