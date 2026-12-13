# Changelog

All notable changes to this project are documented in this file. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.0.1] - 2026-12-13

A fix release: 1.0.0 reached PyPI, but its Pi package was refused by npm. 1.0.1 publishes both.

### Upgrading

- If you installed `modelb-axi` 1.0.0, upgrade it: `uv tool install --reinstall --python 3.14 modelb-axi`.
- `@anthill-tec/modelb-pi` is first published at 1.0.1: install it with `pi install npm:@anthill-tec/modelb-pi`.

### Fixed

- The Pi package `@anthill-tec/modelb-pi` names its repository, so npm accepts its provenance-signed publish.
- `modelb-axi release-check` reports an `npm` release target whose `package.json` lacks a repository URL matching
  the GitHub origin, which npm's provenance check would refuse at publish.

## [1.0.0] - 2026-12-13

The first release of Model B: agent skills, sub-agent definitions, lifecycle hooks and workflow
scripts for the Pi coding agent, delivered by the `modelb-axi` installer. To install it, follow
the [install guide](https://github.com/anthill-tec/model-b/blob/1.0.0/docs/install-guide.md).

### Upgrading

If you ran Model B from a source copy before this release:

- First install the Pi packages the
  [Prerequisites](https://github.com/anthill-tec/model-b/blob/1.0.0/docs/install-guide.md#prerequisites)
  list, among them the required `@anthill-tec/sandesh-pi`; the installer installs Model B's own
  `@anthill-tec/modelb-pi` for you.
- Reinstall `modelb-axi` from PyPI:
  `uv tool install --reinstall --python 3.14 modelb-axi`. Then re-run the installer with
  `--reinstall`, naming every stack you want. See
  [Prerequisites](https://github.com/anthill-tec/model-b/blob/1.0.0/docs/install-guide.md#prerequisites)
  and
  [Installing into your home directory](https://github.com/anthill-tec/model-b/blob/1.0.0/docs/install-guide.md#installing-into-your-home-directory).
- Run `modelb-axi migrate` from the root of each project Model B governs. Run it from the main
  tree, not from a CR's worktree, and add `--dry-run` first to see what it would change. It
  brings the project up to the installed Model B:
  - it records `MODELB_VERSION`, `PROJECT_VISIBILITY` and `PRODUCTION_BRANCH` in the project's
    `.env`. When the visibility is not recorded and you pass no `--visibility`, it asks `gh`;
  - it adds a missing `ORCHESTRATION_MODE` and renames `ORCHESTRATOR_LABEL` to
    `WORKFLOW_ORCHESTRATOR`;
  - it re-renders the agent definitions, the skills, the permission policy, the hook wiring and
    the release workflow.

  It leaves files you have edited alone unless you pass `--force-managed`, and it makes no
  commit, so commit what it changes in tracked files.
- The project permission policy now gates shells:
  - it checks lean-ctx's `ctx_shell` and the process tool as shells, so the paths their commands
    touch meet the same folder checks as a read or a write;
  - `ctx_call`, `lean_ctx` and `ctx_execute` now ask;
  - in a project with lean-ctx, a project extension removes Pi's own `bash` from the session,
    which leaves `ctx_shell` as the only shell;
  - a command wrapped in `env` or `timeout` now asks: use a `NAME=value` prefix, or
    `ctx_shell`'s `env` and `timeout` arguments, instead.

  The policy and the hooks load only in a project Pi trusts. See
  [Project trust](https://github.com/anthill-tec/model-b/blob/1.0.0/docs/install-guide.md#project-trust).

### Added

- `modelb-axi`, published on PyPI. Its installer deploys Model B's skills, hook scripts and
  workflow scripts under `~/.agents` for Pi. Its pre-flight checks Pi's packages, `uv`,
  Sandesh, Crucible's clients, `python3` and each chosen stack's toolchain. Where a missing tool
  can be installed without elevated privileges, it offers to install it.
- Stacks: `arduino`, `bun`, `python`, `quarkus` and `rust`, each with RED, GREEN, VERIFY and
  FIX sub-agent definitions rendered into the project, and `java`, which shares the Maven
  tooling and the `java-stack` skill. Every project also gets a general-purpose agent with the
  approved tools.
- `modelb-axi init` creates a project, and `--dry-run` writes nothing. It writes:
  - a short `AGENTS.md`, the `.env` registry and a `.envrc` for direnv;
  - `crucible.toml`, `CHANGELOG.md`, the hooks, the permission policy, lean-ctx's project
    config and the release workflow.

  It runs `git flow init` when git-flow is installed, and `--register` registers the project on
  the Crucible board.
- `modelb-axi agents` re-renders a project's agent definitions, stack skills, policy and
  lean-ctx config. `--stacks` changes the project's stack list.
- `modelb-axi migrate` brings a governed project up to the installed Model B.
- `modelb-axi release-workflow` renders the project's GitHub release workflow from its stacks and
  release targets: `pypi`, `npm`, `crates`, `maven-central`, `arduino` and `github-assets`.
  - The tests gate every publish, and each test job runs through Crucible's hermetic runner.
  - Every release or hotfix push runs a release rehearsal.
  - The release is created from the production-branch push, with the tag's `CHANGELOG.md`
    section as its notes.
  - A public project also runs its tests on every develop push.
- `modelb-axi release-check` reports what a project still lacks for a release: its workflow, its
  version sources, and its GitHub environments and secrets. It writes nothing.
- A permission policy for each project, read by pi-permission-system:
  - the workflow's tools and skills are allowed, and everything else asks;
  - writes outside the project are allowed only under `/tmp`.
- Lifecycle hooks, compiled into Pi extensions:
  - a direct run of a python, bun, cargo or Maven test runner is blocked, so every test run goes
    through a Crucible client;
  - flow branches are made, merged and tagged only through the `git flow` commands;
  - a multi-track project also blocks writes outside the CR's worktree;
  - an ambient hook shows the Crucible board's status.
- Each project's test declaration is written for Crucible: bun targets, rust nextest profiles,
  Arduino native targets, Maven test tiers, and Python runners and suites.
- Skills rendered into each project for its stacks:
  - `rust-stack`, `java-stack` and `arduino-stack`;
  - `scope-probing`, with the `scope-probe.py` tool, which checks that a scoped test gate picks
    the suites you expect;
  - each stack's `crucible-report-<stack>` skill;
  - `code-health`, for rust projects.
- The user-scope skills: `model-b`, `crucible`, `crucible-register`, `cr-authoring`,
  `gap-analysis`, `git-workflow`, `bootstrap`, `shutdown` and `chrome-ui-relay`.
- The Chrome-UI-Relay skill opens, reads and closes a frontend project's own tabs in your running
  Chrome. It waits for you to accept Chrome's connection prompt.
- Model B's Pi package, `@anthill-tec/modelb-pi`. It routes each sub-agent dispatch to its CR's
  worktree, and keeps the orchestrator inside the worktree it enters.
- Workflow scripts under `~/.agents/scripts/`: `worktree-flow.py`, `gate-lock.sh`,
  `skill-release-gate.py`, `scope-probe.py`, the rust code-health tools, a TOON codec, and
  `schedule_db.py` (transitional).

### Changed

- The Crucible board holds the CR queue and the execution state. Scheduling goes through
  Crucible's API.
- The skills follow Crucible 0.5.0's released clients: test tiers, the test pyramid, agent roles
  bound to cycles, and the plan and milestone verbs.
- Execution knowledge lives in lean-ctx's knowledge store, and each stack's notes live in its
  stack skill.
- Sandesh's own Pi extension is the wake path. As its last step, a shutdown stops the wake
  watcher, confirms it stopped, and only then unregisters its Sandesh address.
- The orchestrator has one identity, `WORKFLOW_ORCHESTRATOR`. It is registered from bootstrap to
  shutdown.
- The files Model B renders into a project are gitignored:
  - this covers `.pi`, `.lean-ctx.toml` and every `.env`;
  - `init --tracked-renders`, or the `# tracked:` line, keeps any of them committed;
  - `worktree-flow.py` links them into each CR's worktree.
- `init` and `agents` record the project root as trusted in Pi.
- `init` changes in four ways:
  - it refuses to overwrite a file it does not own;
  - in an existing repository it commits nothing and leaves `HEAD` where it was;
  - it checks the Sandesh project id by Sandesh's own rule;
  - it records the project's real production branch, which the release workflow uses.
- `crucible.toml` names no default board, so the install's board is used.
- The published Python floor is 3.14. The python stack checks only `python3` at install, and
  bootstrap checks each project's own interpreter and `coverage`.
- A redeploy removes what it no longer deploys. The per-project skill bundles are rendered into
  each project, not deployed into your home directory. The installer backs up the old agent
  definitions under Model B's home, then removes them from Pi's agent directory.
- The workflow rules:
  - a RED phase commits its failing tests on their own, and each phase agent runs only its own
    tests;
  - gap analysis reaches every consumer, and a spec pre-review runs where it pays;
  - a chore is defined, and so is fixing forward;
  - every AXI envelope is read whole;
  - a tool is learned by running it, and files outside the project are read with Pi's built-in
    tools;
  - every agent cleans up its temporary files.
- `worktree-flow.py` merges and never rebases.
- Every project keeps release notes in `CHANGELOG.md`, with an upgrading note first whenever an
  operator must act.

### Removed

- Claude Code support. Pi is the only harness: no Claude Code agents, hook wiring or
  `~/.claude` links.
- The vscode agents.
- The installer's report on your global permission policy. The installer reads that policy only
  for the no-mistakes output verdict, and never writes it.
- `xmlrunner` as a python requirement.

### Fixed

- The installer resolves a single target root and writes atomically. It never overwrites a file
  you have edited unless you pass `--force-managed`.
- Pi hooks load, receive their payload, match their tools, and fail closed where they must.
- Every skill's frontmatter parses, and stays within Pi's limits.
- Model B's TOON codec decodes every shape Crucible's envelopes use.
- The test-runner hooks recognise shell grammar, package-manager forms and Vitest.
- Releases:
  - the release workflow's python test job installs the project before its tests;
  - its bun test job allows 30 seconds a test;
  - `release-check` resolves an SSH host alias in the origin.
- Defects found in the rust code-health tools are fixed.

[Unreleased]: https://github.com/anthill-tec/model-b/compare/1.0.1...HEAD
[1.0.1]: https://github.com/anthill-tec/model-b/compare/1.0.0...1.0.1
[1.0.0]: https://github.com/anthill-tec/model-b/releases/tag/1.0.0
