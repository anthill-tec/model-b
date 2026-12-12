# Repository Guidelines

Project-level contract for every agent/session in this repo. `CLAUDE.md` is a symlink to this file (harness compatibility — the ecosystem is harness-agnostic; never de-symlink it).

## Project Overview

**Model B (MDB)** is the *authoring and distribution repo for an agent-harness workflow system* — not an application. It produces three artifact families and one installer that deploys them:

- **Skill bundles** (`skills-src/`) — Markdown instruction packs consumed by agent harnesses.
- **Generated sub-agent definitions** (`generator/`) — 20 stack×role TDD agents plus `general-purpose`, rendered from templates.
- **Portable lifecycle hooks** (`hooks-src/`) — one neutral schema compiled into per-harness wiring.
- **`modelb_axi`** — the `modelb-axi` CLI: universal installer (deploys the above into a user's harness dirs) + project scaffolder (`init`), and `modelb-axi release-check`, a read-only verb that reports a project's release readiness (its rendered workflow, version sources, prerequisites and, through `gh`, its environments and secrets), and `modelb-axi migrate`, which brings a governed project up to the installed Model B (re-rendering what `agents` and `release-workflow` render, without a commit; offline, except that it reads the origin and runs `gh` to settle `PROJECT_VISIBILITY` when the key is absent and no `--visibility` is given).

Design contract: `docs/research/PRD-model-b-rationalization.md` (decisions **D1–D10**). Evidence base: `audits/2026-07-20-*.md` + `docs/research/DN-rationalization-plan-review.md`. Ontology: `docs/research/DN-model-b-language.md` (LOCKED, see Workflow Rules). Everything is authored repo-locally and reaches a user's machine only through Model B's CLI: the installer (D9/D10) writes the user-scope set under `~/.agents`, and `init` and `agents` render the per-project bundles into the project.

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
| `skills-src/` | 15 skill bundles. Model-B-owned: `model-b`, `crucible`, `cr-authoring`, `git-workflow`, `gap-analysis`, `bootstrap`, `shutdown`, `chrome-ui-relay`, `code-health` (rendered into a rust project). Imported from Crucible, now Model B's, maintained by each Crucible release's doc-sync (see `CRUCIBLE-HANDOVER.md`): `crucible-register`, `crucible-report-{arduino,bun,java,python,rust}`. The installer deploys the rest at user scope; code-health and each crucible-report bundle are rendered into a project's .agents/skills/ by init and agents, never deployed |
| `generator/` | `build.py` renders `templates/{red,green,verify,fix}.md.tmpl` × `stacks/{arduino,bun,python,quarkus,rust}.toml` → `agents/<stack>-<role>-agent.md`, and `templates/general-purpose.tmpl` → `agents/general-purpose.md` (21 files). `generator/stack-skills.toml` declares the stack skills and the stacks each renders for; `generator/skills/<name>/` holds each one's source (a `SKILL.md`, plus `references/` when it has any), which `modelb-axi init` and `modelb-axi agents` render into a project's `.agents/skills/` (CR-MDB-085) |
| `hooks-src/` | `schema.md` (neutral schema v1) + `scripts/` (9 executable stdin/exit protocol scripts, no file extension) |
| `scripts/` | The tool-script asset class (8 adopted + 1 generated): `worktree-flow.py`, `schedule_db.py` (TRANSITIONAL), `skill-release-gate.py`, `rust-code-health.py`, `rust-crate-map.py`, `rust-dead-scan.py`, `gate-lock.sh`, `scope-probe.py`, and `toon.py` generated from `modelb_axi/toon.py`. Deployed to `~/.agents/scripts/` (`deploy.TOOL_SCRIPTS_STORE_RELDIR`) — the ONLY path a Model B surface names; never a `~/.claude` path (not Model B-owned) |
| `tools/` | Repo-only tools, never deployed (not in the wheel, unlike `scripts/`): `coverage-check.py`, the pre-merge gate's coverage check (CR-MDB-073 §S2), run from the repo root |
| `workflows-src/` | The release workflow's parts (`release/*.yml`) and its two scripts (`stamp_version.py`, `changelog_section.py`), rendered into a project's `.github/` by `modelb_axi/workflows.py` — at `init` and by `modelb-axi release-workflow` |
| `contracts/` | Interface contracts: `crucible-envelope.md`, `gate-lock.md`, `sandesh-cli.md`, `lean-ctx.md` (cross-project), `worktree-layout.md` (the `.worktrees/<cr>` string and its six consumers). Repo-only — not shipped in the wheel |
| `docs/research/` | `PRD-model-b-rationalization.md` (D1–D10) + `DN-*.md` design notes |
| `docs/changes/` | `CR-MDB-NNN-*.md` specs; `README.md` is read-only history frozen at CR-MDB-048's merge — the Crucible board holds the queue and the execution state |
| `tests/` | 123 `unittest` modules; mostly structural/contract gates |
| `archive/` | Read-only history: `BASELINE.md` (the wave-0 baseline), `wave1..3/` and `contracts/` (archived files), and `mapping.md` — the living map from every relocated path to where it lives now, gated by `tests/test_archive_mapping.py` (a CR that moves a mapped path updates its row) |
| `audits/` | Dated evidence files backing PRD decisions |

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
python3 tools/coverage-check.py test-reports/"$WORKFLOW_ORCHESTRATOR"/coverage.lcov   # [--baseline <path>], default ./AGENTS.md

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
- `skills-src/CRUCIBLE-HANDOVER.md` — provenance + maintenance contract for the 6 imported bundles. Model B owns their content/bundling/deploy; the Crucible repo owns the client code. Keep imported bundles byte-faithful unless a doc-sync is explicitly in scope.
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
- **Reach tools** for gap analysis, the spec pre-review and close-out: `ctx_graph` (`action=impact`; `action=diff`, `since=develop`), `ctx_callgraph` (`action=callers`), `ctx_explore` and `ctx_compose`. lean-ctx serves `ctx_graph` and `ctx_explore` only under its `standard` or `power` tool profile (or a `tools_enabled` list naming them). A sub-agent has only the tools its definition's `tools:` lists; a `general-purpose` dispatch gets the tools of the project's `general-purpose.md`.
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

Pure **`unittest`** — no pytest, no `conftest.py`, no fixtures/markers. 123 modules in `tests/` (`tests/test_*.py`), each file ending in `if __name__ == "__main__": unittest.main()`. Naming as practised: the wave-1/2 modules use `<Topic><Section>Test` classes (e.g. `ContractsS2Test`) with `test_s<n>_<assertion>` methods; later modules use `<Feature>Test` classes (e.g. `BlockDirectCargoTestScriptTest`) with descriptive method names. A helper more than one module needs lives once in `tests/_helpers.py` and is imported (CR-MDB-032 §S3 gates a module-level helper body defined in two modules).

Every test run goes through the Crucible client, which runs the suite and ingests the result — never a test runner invoked directly. A runner the client cannot drive is a client gap, raised with Crucible.

```bash
python3 ~/.crucible/clients/python-crucible.py test --tests tests.test_hooks --agent CR-MDB-NNN-<cycle id>-RED  # one module
python3 ~/.crucible/clients/python-crucible.py test --tests tests.test_contracts.ContractsS2Test --agent CR-MDB-059-237-RED  # one class
python3 ~/.crucible/clients/python-crucible.py test --agent "$WORKFLOW_ORCHESTRATOR" --log /tmp/full.log  # full suite
PYTHONUSERBASE="$HOME/.local" HOME="$(mktemp -d)" python3 ~/.crucible/clients/python-crucible.py test --agent "$WORKFLOW_ORCHESTRATOR"  # empty HOME
python3 ~/.crucible/clients/python-crucible.py test --python python3.14 --agent "$WORKFLOW_ORCHESTRATOR"  # another interpreter
python3 ~/.crucible/clients/python-crucible.py regression --coverage --agent "$WORKFLOW_ORCHESTRATOR" --project-dir "$PWD"
```

Coverage baseline: 9966/10714 lines (93.0%), the total measured under `pyproject.toml`'s `[tool.coverage]` config (the report omitting `scripts/toon.py`) by CR-MDB-122's pre-merge gate, 2026-12-12 (up from CR-MDB-123's 92.784%), and unchanged at CR-MDB-124's.

Model B's pre-merge gate lints Model B's own Python (CR-MDB-053 §S5), then measures the coverage of the package and every script (CR-MDB-073 §S3), in order. The client reads the coverage source from `pyproject.toml`'s `[tool.coverage.run]` and erases stale coverage data itself before its coverage run, so no step names a source or clears data by hand.

1. **Lint.** `ruff check` from the repository root exits 0, before the gate run; a finding is fixed on the branch before the gate runs.
2. **The real-`HOME` run:** `MODELB_HOME="$(mktemp -d)" XDG_DATA_HOME="$(mktemp -d)" PI_CODING_AGENT_DIR="$(mktemp -d)" python3 ~/.crucible/clients/python-crucible.py pre-merge-gate --agent "$WORKFLOW_ORCHESTRATOR" --cycle <last cycle> --log /tmp/gate.log`.
3. **The other two runs:** the empty-`HOME` run and the clean-runner run stay `test` runs.
4. **The check:** `python3 tools/coverage-check.py test-reports/"$WORKFLOW_ORCHESTRATOR"/coverage.lcov` runs against the branch's `AGENTS.md`. Close-out step 1 has merged develop in, so that file carries develop's baseline. The tool's table goes into the merge sign-off.
5. **A drop** (exit 1) needs the user's explicit approval at sign-off.
6. **The orchestrator records the new total** on the `Coverage baseline:` line, in the close-out's docs-only status-flip commit. That includes a drop the user approved.

- **The first figure.** The `Coverage baseline:` line was added in CR-MDB-073's first cycle, from a measurement under the `[tool.coverage]` config. CR-MDB-073's own gate checks against it, and its status flip records the gate's figure.
- **When develop moves before the merge,** the post-merge develop gate is a coverage run, run as steps 1–2, and a changed total is recorded on develop in a docs-only commit.
- **A `pre-merge-gate` run does not replace the full-suite `test` command** shown above; the `regression --coverage` example measures the same `[tool.coverage.run]` source.

- **Agent ids:** free-form, and a READABILITY habit rather than a parsed key — TDD-role agents by convention `CR-MDB-NNN-<cycle id>-<ROLE>`, the cycle's server id (e.g. `CR-MDB-059-237-RED`), the spec pre-review `CR-MDB-NNN-SPEC-REVIEW` (a VERIFY agent registered as `report` with no cycle, before `plan-file`), orchestrator ops `vidushi-mdb`. The id is assigned by the dispatcher and never minted by the agent; the ROLE is declared at registration via `--role` from the case-exact set `{RED, GREEN, FIX, VERIFY, ORCHESTRATOR, report}` and is never inferred from the id's shape, and the four TDD roles must additionally bind their cycle with `--cycle <id>` (the server refuses an unbound TDD registration 409). Read the client's agent-naming header rather than improvising.
- A run's record lands in `test-reports/<agent>/` — the client's per-agent reports directory for `test --agent <agent>` (gitignored; the client wipes it before each run). A unittest run streams its results through the client's own runner, which writes them there as `crucible-events.ndjson` and sends them to the board as it works; it writes no JUnit report. A coverage run leaves `.coverage` and `coverage.lcov` beside it.
- **Most tests are structural gates, so ordinary edits break them.** They assert repo layout, the state a sandboxed install deploys, SKILL.md frontmatter, byte-identity of imported bundles, reference-router parity, and grep-gates for retired terms (e.g. zero `WORKFLOW_CYCLE_ID`). Renaming a skill, doc, or reference file requires updating its gate.
- Tests import `modelb_axi` directly — run them from the repo root.
- **The suite is expected to be GREEN, and hermetic** — no test writes to or depends on the real home, except to read Crucible's installed clients (CR-MDB-032 §S1/§S2) and one installed Pi package's released source — the pi-subagents service key, under `$PI_CODING_AGENT_DIR`, else `~/.pi/agent` (CR-MDB-039). Baselines for the full suite through the client (`python-crucible.py test`), measured 2026-12-11 by the pre-merge gate at CR-MDB-124's `VERIFY findings (F1, N1, N2)` cycle through the Crucible 0.5.0 client, with `MODELB_HOME`/`XDG_DATA_HOME` pointed at temp dirs (the client counts each passing subtest as a result, so a run reports more results than tests):
  - real `HOME` (Crucible clients installed): **6007 tests, 0 failures, 0 errors, 1 skip** (16,974 results), with `PI_CODING_AGENT_DIR` also pointed at a temp dir — the pi-subagents service-key check, its package absent there (with it unset and pi-subagents installed, that check runs: 0 skips).
  - empty `HOME` (a fresh temp dir; `PYTHONUSERBASE` keeps user site-packages; `PI_CODING_AGENT_DIR` at a temp dir): **5997 tests, 0 failures, 0 errors, 18 skips** (16,921 results; the four installed-Crucible conformance classes in `test_declaration_schema` and the installed client's `project-create` parsing class in `test_init_register` skip in `setUpClass`, so each counts as one skip); the temp dir is still empty afterwards.
- **Every skip is an absent installed Crucible client, an absent `pi` CLI, an absent `sandesh` CLI, an absent installed pi-subagents, a shallow clone, or develop not resolvable.** A test that reads Crucible's released surface resolves it through `~/.crucible/crucible-clients.json` and skips, naming that manifest, when the manifest, its entry or the file is missing — the toon conformance oracle (2), the gate-lock read (1), the present-manifest half of `ManifestResolvedOracleS1Test` (1), the scaffolded-key resolution in `test_project_registry_schema` (1), the installed clients' `--help` flag check in `test_skill_bundle_guards` and its bite proof (2), the arduino stack's verbs and flags against the installed client in `test_stack_reference_material` (1), the installed declaration schema's and the installed arduino, maven and python clients' conformance classes in `test_declaration_schema` (4), the installed python client's parse of the `init --register` argv in `test_init_register` (1) — and `ClientContractS3Test` skips its four checks when the released client files under `~/.crucible/clients/` are absent. The `pi` CLI (with `node` and the jiti it ships) must be on `PATH`: without it the loader-driven classes skip in `setUpClass`, eight in `test_pi_hook_runtime`, four in `test_pi_worktree_isolation`, one in `test_project_tools_setup` (the real Pi session without `bash`) and three in `test_skill_frontmatter` (its Pi skill-loader class, plus the two missing-export proofs that need a real `node`; one with `node` present). Without an installed pi-subagents, `test_pi_worktree_isolation`'s service-key contract check (1) skips, naming the path it looked for (`npm/node_modules/@gotgenes/pi-subagents/src/service/service.ts` under `$PI_CODING_AGENT_DIR`, else `~/.pi/agent`). Without `sandesh` on `PATH`, `test_sandesh_cli_forms`'s `--help` conformance class skips its three checks in `setUpClass`. A shallow clone or an absent `git` skips `test_archive_mapping`'s real-map row check (1) after every other row rule has run, because its Moved-by shas cannot be resolved. With neither `develop` nor `origin/develop` resolvable, `ClosedCrSpecsUntouchedTest` and CR-MDB-073's two §S4 gates skip. Nothing else skips. **A failure is a regression, not a known-bad** — investigate it; `audits/2026-09-21-codebase-review-tests.md` diagnoses the pre-CR-MDB-021 state.
- The pre-merge gate runs one interpreter, the 3.14 floor: the suite is not run across a matrix of Python versions.
- TDD is mandatory: RED before GREEN. RED commits its failing tests on their own (a test-only commit); every other commit is on a clean build with its tests passing, and nothing stays red past the cycle's GREEN or across a merge.

## Workflow Rules (Model B, solo)

- Solo project; orchestrator **`vidushi-mdb`** (`$WORKFLOW_ORCHESTRATOR`). Sandesh project `ModelB`, address `Mainline - ModelB`.
- **Model B is solo:** its `.env` holds `ORCHESTRATION_MODE=solo`, and its CRs run in the main tree, with no worktree, through the git flow commands (`git-workflow` § The git flow commands): `git flow feature start <CR-id>-<slug>`, develop merged into the feature branch while on it, `git flow feature finish`.
- **Wave** = a grouping of CRs marking an execution boundary (solo: a redesign point). Setup tasks and releases are NOT waves; a release is a boundary event, not a CR.
- Plans are filed at CR start via the Crucible client: `plan-file --cr <id> --title <t> --cycle "<label>" --cycle-kind red-green --cycle "<label>" --cycle-kind verify --wave <n> --agent "$WORKFLOW_ORCHESTRATOR"`; the registered `--agent` id is the plan's orchestrator (the free-text label flag is retired) and every filed cycle declares its own kind. **Cycle ids are server-assigned — never guessed.** Cycle labels: `<label> (§S…)`.
- Post a `milestone` at every workflow moment: `--type gap-analysis` when gap analysis completes, `--type design-review` when the orchestrator has folded a spec pre-review's findings into the spec, `--type stage-flip --label "<CR> <cycle label> done"` at each cycle-done; `cr-merged` fires automatically from `cr-close --commit <sha> --agent <id>`.
- Close-out order (`orchestration-common.md` § Close-out): merge `develop` into the feature branch until behind=0; run the pre-merge gate while the plan's last cycle is still active, bound to it with `--cycle`; `cycle-done`, which frees the binding; the merge sign-off; the spec's `**Status:**` flip and the `Coverage baseline:` line together, the branch's last commit; the merge; `cr-close`; then removing `test-reports/<agent>/` for each of the CR's agents (its RED, GREEN, VERIFY, FIX and spec pre-review agents) and each private `--reports` directory a parallel agent used, the orchestrator's own folder staying.
- **A docs-only commit to `develop` runs the doc gates, never the full suite** (user ruling 2026-10-29). Before committing, the orchestrator runs these modules through the client, by name: `tests.test_client_path_anchoring`, `tests.test_project_registry_schema`, `tests.test_suite_hygiene`, `tests.test_archive_mapping`, `tests.test_cite_by_symbol`, `tests.test_harness_neutral_skills`, `tests.test_axi_envelope_read_whole`, `tests.test_orchestration_rules_from_crucible`, `tests.test_raw_runner_guard`, `tests.test_tooling_detachment`, `tests.test_claude_era_retirement` and `tests.test_prd_criteria`, plus the module that pins the file edited where one does (for example `tests.test_install_guide` for the install guide). Between a CR's cycles the orchestrator runs no suite at all: VERIFY runs the feature's tests, and the pre-merge gate the regression.
- Wave-boundary gate: no-mistakes via `gate-run --intent <goal> --agent "$WORKFLOW_ORCHESTRATOR"`, ingested as gate evidence. The repository's `crucible.toml` declares `[gate] skip = ["push", "pr", "ci"]`, which the gate applies: `push` would push the branch the gate runs on (a release branch's push fires the release rehearsal); `pr` would open a pull request, which a git-flow project merging directly never has; and `ci` watches that pull request's checks, so a gate that ran it would block until `ci_timeout`. An explicit `--skip` replaces that declaration, and `--skip ""` skips nothing. The gate reads `REPO_OWNER` from `.env`. The intent tells the gate not to stop any server it did not start.
- Ontology `docs/research/DN-model-b-language.md` is **LOCKED** — a frozen import of Crucible's `DN-model-b-language.md` (origin `a9a8f57`, imported 2026-09-21 by user ruling so no Model B surface reads the Crucible checkout). Cite it, never fork it; divergence goes to Crucible over Sandesh (#1336 lineage).
- Load-on-demand references: `model-b` skill (orchestration), `crucible` skill (test lifecycle), `cr-authoring` (CR/PRD/DN), `gap-analysis` (before any CR), `git-workflow`, `bootstrap`/`shutdown`.
