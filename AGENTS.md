# Repository Guidelines

Project-level contract for every agent/session in this repo. `CLAUDE.md` is a symlink to this file (harness compatibility — the ecosystem is harness-agnostic; never de-symlink it).

## Project Overview

**Model B (MDB)** is the *authoring and distribution repo for an agent-harness workflow system* — not an application. It produces three artifact families and one installer that deploys them:

- **Skill bundles** (`skills-src/`) — Markdown instruction packs consumed by agent harnesses.
- **Generated sub-agent definitions** (`generator/`) — 20 stack×role TDD agents plus `general-purpose`, rendered from templates.
- **Portable lifecycle hooks** (`hooks-src/`) — one neutral schema compiled into per-harness wiring.
- **`modelb_axi`** — the `modelb-axi` CLI: universal installer (deploys the above into a user's harness dirs) + project scaffolder (`init`), and `modelb-axi release-check`, a read-only verb that reports a project's release readiness (its rendered workflow, version sources, prerequisites and, through `gh`, its environments and secrets), and `modelb-axi migrate`, which brings a governed project up to the installed Model B (re-rendering what `agents` and `release-workflow` render, without a commit; offline, except that it reads the origin and runs `gh` to settle `PROJECT_VISIBILITY` when the key is absent and no `--visibility` is given).

Goals, rules and principles: `docs/architecture.md`; words: `docs/dictionary.md`. Both bind above this file and every skill, and change only by the user's ruling. The PRD (`docs/research/PRD-model-b-rationalization.md`, decisions D1–D10) and the earlier design notes are frozen as history; `docs/research/DN-restructuring-plan.md` orders the current work. Everything is authored repo-locally and reaches a user's machine only through Model B's CLI: the installer (D9/D10) writes the user-scope set under `~/.agents`, and `init` and `agents` render the per-project bundles into the project.

## Architecture & Data Flow

Two flows, one CLI (`modelb_axi/cli.py:main`), selected by whether `$MODELB_HOME/install.toml` exists:

```
INSTALLER (no install.toml)
  preflight.run_preflight()      # probe uv / Crucible / Sandesh -> deps verdicts
  -> harness.detect|select()     # roster: pi alone (shutil.which("pi"))
  -> deploy.deploy_assets()      # skills-src/* minus the per-project bundles generator/project-bundles.toml
                                 # declares -> <target>/.agents/skills (store; no per-harness links)
                                 # hooks-src/scripts/* -> <target>/.agents/hooks/scripts
  -> historical.remove_definitions() # the frozen old agent definitions: backed up under MODELB_HOME, then removed
  -> config.write_install_toml() # LAST, atomic (tmp + os.replace); sha256 manifest

SCAFFOLD (`modelb-axi init`, scaffold.run_init)
  validate flags -> plan_files() -> render templates (_render_env, _render_agents_md incl. its
  Setup section, ...) -> docs/changes/.gitkeep  # the Crucible board holds the queue; no queue README
  -> _hook_instances(stacks, mode) -> hooks.compile_wiring()
  -> per-project bundles + stack skills -> <project>/.agents/skills/
  -> git init (+ optional commit) -> axi.envelope("init", ok, ...) on stdout
  # Model B's own docs/changes/README.md is read-only history, frozen at CR-MDB-048's merge

MIGRATE (`modelb-axi migrate`, scaffold.run_migrate) — a governed project to the installed Model B
  read + validate .env (stacks, RELEASE_TARGETS, mode, hook-script store) -> every render in memory
  -> .env repairs -> agents renders -> marked hook wiring -> release workflow -> .gitignore block
  -> Pi trust -> MODELB_VERSION LAST -> axi.envelope("migrate", ok, ...) on stdout
  # no commit; offline unless PROJECT_VISIBILITY is absent and no --visibility is given
  # (then it reads the origin and runs gh); --dry-run plans every write and writes nothing
```

Key invariants:
- **Idempotence by hash.** `deploy.sha256_file` compares source/dest/prior-manifest hashes; hand-modified destinations are *skipped*, not clobbered, unless `--force-managed`.
- **Hook compilation is one-way.** Neutral instance `{event, matcher, command, tier, timeout, fail_direction}` → `hooks.validate_schema` → `hooks.compile_wiring` emits `.pi/extensions/*.ts` for Pi, the only harness. Pi honours `fail_direction`, so a `closed` hook is emitted like any other — there is no refusal path; a harness id outside the roster raises `UnknownHarnessError` before anything is written.
- **Machine channel vs human channel.** AXI envelopes (`modelb_axi/axi.py:envelope`) go to **stdout**; human progress lines to **stderr**.
- **Asset root resolution.** `deploy.default_asset_root()` prefers packaged `modelb_axi/_assets/…` (wheel force-include), falls back to the repo dirs.

## Key Directories

| Path | Purpose |
|---|---|
| `modelb_axi/` | The CLI package. `cli.py` (argparse shell), `scaffold.py` (init/emit), `deploy.py` (manifest deploy), `hooks.py` (schema + per-harness compiler), `config.py` (install.toml r/w), `harness.py` (roster/detect), `preflight.py` (dep probes), `axi.py` (envelope codec), `declaration.py` (test-declaration schema reader + writers) |
| `skills-src/` | 15 skill bundles. Model-B-owned: `model-b`, `crucible`, `cr-authoring`, `git-workflow`, `gap-analysis`, `bootstrap`, `shutdown`, `chrome-ui-relay`, `code-health` (rendered into a rust project). Imported from Crucible, now Model B's, reduced to who runs what with the client's help as the reference, and not synced after a Crucible release (see `CRUCIBLE-HANDOVER.md`): `crucible-register`, `crucible-report-{arduino,bun,java,python,rust}`. The installer deploys the rest at user scope; code-health and each crucible-report bundle are rendered into a project's .agents/skills/ by init and agents, never deployed |
| `generator/` | `build.py` renders `templates/{red,green,verify,fix}.md.tmpl` × `stacks/{arduino,bun,python,quarkus,rust}.toml` → `agents/<stack>-<role>-agent.md`, and `templates/general-purpose.tmpl` → `agents/general-purpose.md` (21 files). `generator/stack-skills.toml` declares the stack skills and the stacks each renders for; `generator/skills/<name>/` holds each one's source (a `SKILL.md`, plus `references/` when it has any), which `modelb-axi init` and `modelb-axi agents` render into a project's `.agents/skills/` (CR-MDB-085) |
| `hooks-src/` | `schema.md` (neutral schema v1) + `scripts/` (9 executable stdin/exit protocol scripts, no file extension) |
| `scripts/` | The tool-script asset class (8 adopted + 1 generated): `worktree-flow.py`, `schedule_db.py` (TRANSITIONAL), `skill-release-gate.py`, `rust-code-health.py`, `rust-crate-map.py`, `rust-dead-scan.py`, `gate-lock.sh`, `scope-probe.py`, and `toon.py` generated from `modelb_axi/toon.py`. Deployed to `~/.agents/scripts/` (`deploy.TOOL_SCRIPTS_STORE_RELDIR`) — the ONLY path a Model B surface names; never a `~/.claude` path (not Model B-owned) |
| `tools/` | Repo-only tools, never deployed (not in the wheel, unlike `scripts/`): `coverage-check.py`, the pre-merge gate's coverage check (CR-MDB-073 §S2), run from the repo root |
| `workflows-src/` | The release workflow's parts (`release/*.yml`) and its two scripts (`stamp_version.py`, `changelog_section.py`), rendered into a project's `.github/` by `modelb_axi/workflows.py` — at `init` and by `modelb-axi release-workflow` |
| `contracts/` | Interface contracts: `crucible-envelope.md`, `gate-lock.md`, `sandesh-cli.md`, `lean-ctx.md` (cross-project), `worktree-layout.md` (the `.worktrees/<cr>` string and its six consumers). Repo-only — not shipped in the wheel |
| `docs/` | `architecture.md` and `dictionary.md`, which bind; `research/`: design notes, and the PRD and earlier notes frozen as history |
| `docs/changes/` | `CR-MDB-NNN-*.md` specs; `README.md` is read-only history frozen at CR-MDB-048's merge — the Crucible board holds the queue and the execution state |
| `tests/` | The `unittest` suite |
| `archive/` | Read-only history: `BASELINE.md` (the wave-0 baseline), `wave1..3/` and `contracts/` (archived files), and `mapping.md` — the living map from every relocated path to where it lives now |
| `audits/` | Dated evidence files behind earlier decisions and the restructuring |

## Development Commands

```bash
# Install the CLI (uv tool; no lockfile committed)
uv tool install --python 3.14 .
modelb-axi --version

# Installer / scaffold (always sandbox with --target-root when experimenting)
modelb-axi --yes --harnesses pi --target-root /tmp/mdb-sandbox
modelb-axi init --name "Foo" --token foo --acronym FOO --stacks python \
  --mode solo --target /tmp/foo --dry-run     # --dry-run writes NOTHING

# Regenerate sub-agent definitions (deterministic; --check fails on drift)
python3 generator/build.py --list
python3 generator/build.py --check
python3 generator/build.py --stacks python --roles red,green

# Tests — see "Testing & QA" (every run goes through the Crucible client)
python3 ~/.crucible/clients/python-crucible.py test --agent <agent-id> --log /tmp/full.log

# The pre-merge gate's coverage check (stdlib; writes nothing; exit 0 pass, 1 drop, 2 error)
python3 tools/coverage-check.py test-reports/"$WORKFLOW_ORCHESTRATOR"/coverage.lcov --baseline <saved run envelope>   # the previous gate's coverage, from the board

# Lint (CR-MDB-053): the rule set lives in pyproject.toml's [tool.ruff]; run from the repo root
uv tool install ruff                 # get ruff, a development tool (never a runtime dependency)
ruff check                           # exit 0 = clean; the pre-merge gate's first step
```

There is **no** Makefile/justfile. Ruff is configured, as a development tool, with the rule set pinned in `pyproject.toml`; no formatter or type checker is. `ruff check` is the only lint command; beyond its rules, match surrounding style by hand. One workflow runs on GitHub, `.github/workflows/release.yml`:

- its test job runs the suite on every release, hotfix and `master` push and every published release, on a clean runner, outside any agent session;
- Model B is public, so the test job also runs on every `develop` push, and there only the test jobs run;
- it rehearses the release on release and hotfix pushes (the stamped dev version to TestPyPI, the npm dry-run publish, the notes check);
- it creates the release from the `master` push (recovery: dispatch the workflow on `master`);
- it publishes to PyPI and npm on the release event, every publish gated on the tests;
- the workflow is rendered from `workflows-src/`, never hand-edited: `modelb-axi release-workflow` renders it again.

A brief that may run `modelb-axi` pins `--modelb-home` / `--target-root` and exports `MODELB_HOME`, `XDG_DATA_HOME`, `HOME` and `PI_CODING_AGENT_DIR` to sandbox dirs, so no run touches the real installation.

## Code Conventions & Common Patterns

- **Stdlib only.** `pyproject.toml` declares zero runtime dependencies. `argparse`, `pathlib`, `tomllib`, `hashlib`, `subprocess`, `shutil`, `string.Template`, `json`, `re`. Adding a third-party import is a design change — raise it first. There is no TOML *writer* in stdlib, hence the hand-rolled serializer in `config.py`.
- **Plain dicts, not dataclasses.** Hook instances, manifests, and compiler reports are `dict` / `list[dict]`. Type hints on signatures (`def compile_wiring(...) -> dict:`), module-level docstrings citing the governing CR section (`"""… (CR-MDB-015 §S2/§S4)."""`).
- **Typed exceptions, exit codes from `main()`.** `ScaffoldError`, `DeployError`, `UnknownHarnessError`. Validate everything *before* the first write; a failed run leaves no `install.toml`.
- **Atomicity.** Config writes go through a temp file + `os.replace` in the same directory.
- **No async, no DI, no globals-as-state.** State flows through function arguments and return values; subprocess calls are synchronous.
- **Naming.** Private helpers `_leading_underscore`; env/flag precedence is always *flag > env > default* (`resolve_modelb_home`, `resolve_target_root`).
- **Hook scripts** (`hooks-src/scripts/*`): python3, stdlib-only, harness-agnostic, read a JSON payload on stdin, `exit 0` = allow, `exit 2` + `{"decision":"block","reason":…}` = block. Any `block-*` script is *security-class* and MUST declare `fail_direction`. Informational hooks never block. Missing git/project root → silently allow.
- **Fix the source, never the output.** Never hand-edit a rendered agent definition or a deployed skill — fix `generator/` or `skills-src/`, then re-render (`generator/build.py build`) or redeploy. An emergency live fix is recorded, and carried back to the source, in the same session.
- **Docs.** Sections are `§S1, §S2, …` and are cited from code, tests, and commit messages. PRD decisions are `D1–D10`. CR ids are flat `CR-MDB-NNN`.
- **Commits.** Conventional commits (`type(scope): desc`). **Never** add AI/Claude attribution of any kind. Work happens on `develop`; feature branches `feature/CR-MDB-NNN-<slug>`.

## Important Files

- `modelb_axi/cli.py` — entry point (`[project.scripts] modelb-axi = "modelb_axi.cli:main"`), also runnable as `python3 -m modelb_axi`.
- `pyproject.toml` — hatchling; `force-include` maps `skills-src`, `generator`, `scripts`, `hooks-src`, `workflows-src` into `modelb_axi/_assets/` (`contracts/` is repo-only: no runtime consumer, not in the wheel or the sdist). **Any new asset root must be added there or it will not ship in the wheel.**
- `pyproject.toml`'s `[tool.coverage.run]` (`source`, `patch = ["subprocess"]`) and `[tool.coverage.report]` (`omit` of the generated `scripts/toon.py`) — the config every coverage run measures under (CR-MDB-073 §S1); the client reads `source` itself when no `--cov-source` is passed, as no command here passes one, and its entries are the areas `tools/coverage-check.py` reports.
- `pyproject.toml`'s `[tool.ruff]` (`required-version`, `target-version`, `extend-include` of the extensionless hook scripts, `extend-exclude` of the generated and non-shipped trees) and `[tool.ruff.lint]` (`select`) — Model B's pinned lint rule set (CR-MDB-053 §S1), beside the coverage tables; `ruff check` from the repository root runs it.
- `.env` — static naming registry (gitignored; must exist locally): `PROJECT_NAME`, `PROJECT_TOKEN=modelb`, `PROJECT_ACRONYM=MDB`, `ORCHESTRATION_MODE=solo`, `WORKFLOW_ORCHESTRATOR=vidushi-mdb`, `REPO_OWNER=antojk`, `CRUCIBLE_PROJECT_KEY`.
- `hooks-src/schema.md` — the neutral hook schema v1; the compiler in `hooks.py` is its only consumer.
- `skills-src/CRUCIBLE-HANDOVER.md` — provenance of the 6 imported bundles. Model B owns their content, bundling and deploy; Crucible owns the clients they name.
- `docs/changes/README.md` — read-only history, frozen at CR-MDB-048's merge: the queue and the execution state are on the Crucible board (filed with `cr-plan`/`cr-depends`/`wave-sequence`). Never run `queue-file` against it — it would replace the board's queue with its rows.
- `contracts/*.md` — the interface you must honour when touching Crucible/Sandesh/lean-ctx integration.
- `.claude/settings.local.json` — local tool permission allowlist only.

## Runtime/Tooling Preferences

- **Python ≥ 3.14** (`tomllib`); the published floor, `requires-python = ">=3.14"`. Package manager: **uv** (`uv tool install --python 3.14 .`); no `uv.lock`, no `requirements.txt`.
- Crucible's installed clients, `~/.crucible/clients/<stack>-crucible.py` (listed in `~/.crucible/crucible-clients.json`, installed by Crucible's own installer), are the only sanctioned client surface — never a checkout of the Crucible project. Model B ships, vendors and maintains none of them.
- Prefer lean-ctx reads (`ctx_read`/`ctx_search`/`ctx_shell`/`ctx_tree`) over raw file/grep/shell calls.
- **Outside the project folder, read with the built-in `read`, `grep`, `find` and `ls`.** The permission policy lets lean-ctx's file tools read outside the project only where writing is allowed too: pi-permission-system checks an extension tool in both directions (CR-MDB-105 §S2.3). `ctx_shell` and `process` are checked as shells, like `bash`: a path a command reads needs a folder where reading is allowed, and a path it writes needs a folder where writing is allowed. A command sets a variable with a `NAME=value` prefix, or passes `ctx_shell`'s `env` and `timeout` arguments, rather than running through `env` or `timeout`, which would ask. (CR-MDB-121 §S3)
- **Every AXI command runs through `ctx_shell` with `raw=true`.** The AXI commands are the Crucible clients, `sandesh`, `modelb-axi`, `worktree-flow.py`, `gh-axi`, `chrome-devtools-axi` and `lavish-axi`; compression can cut or reshape their envelopes. A long run redirects both streams (`> /tmp/<run>.out 2>&1`) to a file under `/tmp`. That file is read with the built-in `read` from the envelope's first line (the last line that begins `axi:`) to its end; a search may only locate that line's number. When Pi truncates a run, its notice names the full-output file; the envelope is read whole from it with `read` `offset`/`limit`.
- **Learning a tool by running it** (CR-MDB-119 §S4): An axi CLI, a harness extension's tool or an MCP tool is learned by calling it and following what it answers (its `--help`, and its envelope's `error`, `help[]` and `warnings`); its source, its checkout and its installed package directory are never read; a tool that is not installed is reported to the user.
- **Temporary files:** Scratch files go under `/tmp`; a temporary file or folder created anywhere else is removed by whoever created it as soon as its purpose is met, and one a sub-agent creates to pass its findings to the orchestrator is removed by the orchestrator once it has read it.
- **lean-ctx's context ledger is machine-wide.** Ignore its evict hints, and never evict or reset it during a run.
- **A repo-wide search from the main checkout skips `.worktrees/`.** The directory is gitignored, and lean-ctx's walkers also prune it. Search a CR's in-flight code by passing its worktree's path, `.worktrees/<cr>`, never `.worktrees` itself.
- **Reach tools** for the gap analysis, the audit and close-out: `ctx_graph` (`action=impact`; `action=diff`, `since=develop`), `ctx_callgraph` (`action=callers`), `ctx_explore` and `ctx_compose`. lean-ctx serves `ctx_graph` and `ctx_explore` only under its `standard` or `power` tool profile (or a `tools_enabled` list naming them). A sub-agent has only the tools its definition's `tools:` lists; a `general-purpose` dispatch gets the tools of the project's `general-purpose.md`.
- Confirm destructive operations; delegate super-user ops to the user. The installer removes the frozen historical agent definitions from Pi's agent directory only after copying each into a backup under `MODELB_HOME` (CR-MDB-120 §S3).
- Crucible: the **production** board only (`127.0.0.1:3849`), reached through the released client's API — never its database, never a dev instance.
- Model B never mutates `~/.claude` directly — the `modelb-axi` installer is the only deployment channel (PRD §D9/§D10), and the repo-local authoring rule means no CR writes there at all. The user's own dotfile-manager discipline is out of scope for this file.
- **Electronics returns as a generated stack through CR-MDB-102 only** (PRD D7, exclusion lifted 2026-11-10): until it merges, no electronics agent or skill is migrated, documented or generated outside that CR, and `hw-crucible.py`/anthill-forge stay retired.

## Workflow tools

**SoL-Pi** (a Pi extension: upstream NVlabs/SoL-Pi, here the fork anthill-tec/SoL-Pi) is a prerequisite of every Model B project on Pi (DN-multi-harness-deploy-model §D28). It cuts repeated work in long sessions with four mechanisms, each switched on in `.pi/sol-pi.json`:
- **Action Fusion:** `edit` and `write` are SoL-Pi's, and can run a follow-up check in the same call (`then_run`).
- **ObservationPack:** a large repeated tool result becomes a handle, recalled exactly, page by page, with `obs_recall`.
- **Evidence-Preserving Reducer:** a long diagnostic log becomes a compact receipt, written by the model `.pi/sol-pi.json` names and kept only when every quotation matches the archived source.
- **Online Context Compact:** completing an `update_plan` step marks a point where Pi may compact the context.

How to use each tool is in its own description; it is not repeated here.
- **Config:** Pi reads `.pi/sol-pi.json` only in a trusted project; otherwise SoL-Pi uses `~/.pi/agent/sol-pi.json`. Its settings are changed by re-running SoL-Pi's own setup for the project, not by hand. Like the rest of `.pi/` and `.lean-ctx.toml`, it is machine-specific: rendered here by `modelb-axi agents` and SoL-Pi's setup, and gitignored, never committed, in this repository as in every project (user 2026-11-11, superseding the dogfooding exception; DN-multi-harness-deploy-model §D28).
- **`then_run` is worth using:** fusing an edit with its follow-up check saves a model turn. It follows the rules of any shell call: a test run in it goes through the Crucible client (§ Testing & QA), and an AXI command's output is redirected to a file under `/tmp` and read whole (§ Runtime/Tooling Preferences).

## Testing & QA

Pure `unittest`, in `tests/test_*.py`; a helper two modules need lives once in `tests/_helpers.py`. Tests import `modelb_axi` directly, so they run from the repository root. Every run goes through the Crucible client, under a sandbox (`MODELB_HOME`, `XDG_DATA_HOME` and `PI_CODING_AGENT_DIR` at temp dirs, set inline):

```bash
python3 ~/.crucible/clients/python-crucible.py test --tests tests.test_hooks --agent <id>   # a module, class or method
python3 ~/.crucible/clients/python-crucible.py regression --coverage --agent "$WORKFLOW_ORCHESTRATOR" --project-dir "$PWD"
```

**The pre-merge gate,** run by the orchestrator while the plan's last cycle is active:

1. `ruff check` exits 0.
2. `pre-merge-gate --agent "$WORKFLOW_ORCHESTRATOR" --cycle <last cycle>`, sandboxed: the full suite with coverage.
3. The same suite with an empty `HOME` (`PYTHONUSERBASE="$HOME/.local" HOME="$(mktemp -d)"`), which must leave that folder empty, and on a clean runner.
4. The coverage check: save the previous gate's coverage run from the board (`python3 <client> run <event> --files all > /tmp/<tag>/baseline.out`), then `python3 tools/coverage-check.py test-reports/"$WORKFLOW_ORCHESTRATOR"/coverage.lcov --baseline /tmp/<tag>/baseline.out`. A drop (exit 1) needs the user's approval at the sign-off.

No test count or coverage figure is kept in this file: the board holds them. The suite is hermetic, and a test skips only when something outside the repository is absent (an installed Crucible client, `pi`, `sandesh`, pi-subagents, the git history or a resolvable `develop`), naming what it looked for. A failure is a regression: investigate it.

## Workflow Rules (Model B, solo)

- Solo project; orchestrator **`vidushi-mdb`** (`$WORKFLOW_ORCHESTRATOR`). Sandesh project `ModelB`, address `Mainline - ModelB`.
- **Model B is solo:** its `.env` holds `ORCHESTRATION_MODE=solo`, and its CRs run in the main tree, with no worktree, through the git flow commands (`git-workflow` § The git flow commands): `git flow feature start <CR-id>-<slug>`, develop merged into the feature branch while on it, `git flow feature finish`.
- **Wave** = a grouping of CRs marking an execution boundary (solo: a redesign point). Setup tasks and releases are NOT waves; a release is a boundary event, not a CR.
- Plans are filed at CR start via the Crucible client: `plan-file --cr <id> --title <t> --cycle "<label>" --cycle-kind red-green --cycle "<label>" --cycle-kind verify --wave <n> --agent "$WORKFLOW_ORCHESTRATOR"`; the registered `--agent` id is the plan's orchestrator (the free-text label flag is retired) and every filed cycle declares its own kind. **Cycle ids are server-assigned — never guessed.** Cycle labels: `<label> (§S…)`.
- Post a `milestone` at every workflow moment: `--type gap-analysis` when the gap analysis completes, `--type stage-flip --label "<CR> <cycle label> done"` at each cycle-done; `cr-merged` fires automatically from `cr-close --commit <sha> --agent <id>`.
- Close-out order (`orchestration-common.md` § Close-out): merge `develop` into the feature branch until behind=0; run the pre-merge gate while the plan's last cycle is still active, bound to it with `--cycle`; `cycle-done`, which frees the binding; the merge sign-off; the spec's `**Status:**` flip, the branch's last commit; the merge; `cr-close`; then removing `test-reports/<agent>/` for each of the CR's agents (its RED, GREEN, VERIFY, FIX and AUDIT agents) and each private `--reports` directory a parallel agent used, the orchestrator's own folder staying.
- **A docs-only commit to `develop` runs no doc gate:** prose is never tested (`docs/architecture.md`, rule of building 3; user ruling 2026-12-19, overriding that of 2026-10-29). Between a CR's cycles the orchestrator runs no suite at all: VERIFY runs the feature's tests, and the pre-merge gate the regression.
- Wave-boundary gate: no-mistakes via `gate-run --intent <goal> --agent "$WORKFLOW_ORCHESTRATOR"`, ingested as gate evidence. The repository's `crucible.toml` declares `[gate] skip = ["push", "pr", "ci"]`, which the gate applies: `push` would push the branch the gate runs on (a release branch's push fires the release rehearsal); `pr` would open a pull request, which a git-flow project merging directly never has; and `ci` watches that pull request's checks, so a gate that ran it would block until `ci_timeout`. An explicit `--skip` replaces that declaration, and `--skip ""` skips nothing. The gate reads `REPO_OWNER` from `.env`. The intent tells the gate not to stop any server it did not start.
- Model B's words are `docs/dictionary.md`'s, and its goals and rules `docs/architecture.md`'s; both bind above this file and every skill. `docs/research/DN-model-b-language.md` (imported from Crucible 2026-09-21) stays as it was written; the dictionary refines it.
- Load-on-demand references: `model-b` skill (orchestration), `crucible` skill (test lifecycle), `cr-authoring` (CR/PRD/DN), `gap-analysis` (before any CR), `git-workflow`, `bootstrap`/`shutdown`.
