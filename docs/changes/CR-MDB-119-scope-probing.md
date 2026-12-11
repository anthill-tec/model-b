# CR-MDB-119 — Scope probing, and learning a tool by running it

**Status:** COMPLETED (plan 291, cycles 435–438; VERIFY 437 found no defects; S1–S3 and N1–N3 fixed by the user's
ruling in FIX cycle 438; editable-install run and pre-merge gate 5868 tests, 16,516 results, 0 failed, 1 pending; empty
`HOME` 5858 tests, 18 skips, the home left empty; clean runner 5794 tests, 0 failed, 33 skips; coverage 9708/10457,
92.8%, the drop from 93.1% approved by the user; merge approved by the user 2026-12-11). Filed 2026-12-06 as a seed by the user's ruling on Crucible's #1839 §4. Specified 2026-12-11 from
the gap analysis and the user's rulings R1–R7. Pre-review: ran (CR-MDB-119-SPEC-REVIEW, FOLD-FIRST, P1–P12, all folded
2026-12-11). It was due because the CR adds a deployed tool script that drives another project's client surface and a
rendered skill, and its gap analysis needed the user's rulings.
**Type:** feature (a tool script, a stack skill, the stack-skill declaration, an orchestration rule)
**Priority:** P1 — release 1.0.0, wave 2, after CR-MDB-115 (the board is authoritative: read `queue`).
**Points:** 8 (user, 2026-12-06). Widened 2026-12-11 by ruling R7 (prose only).
**Depends on:** CR-MDB-115 (merged: when a project starts scoping). Off the board: Crucible 0.5.0 installed locally
(`[gate.scope]`, `pre-merge-gate --scope`, `scopeSelection`); Crucible's answer to #1848 (the fixtures, R6).
**Labels:** gate, scope, skills, generator, scripts, crucible, orchestration

**Design reference:**
- DN-multi-harness-deploy-model §D26, amended 2026-12-06 and 2026-12-11 (R5).
- Crucible's #1839 §4 (the recommendation, its reference `scope-probe.sh` and probe set) and §6; Model B's #1848 and Crucible's answer #1849 (the
  recorded envelopes, the stage-failure, `CARGO_TARGET_DIR` and unattributed-run answers).
- CR-MDB-085 (stack skills rendered per project); CR-MDB-022 §S4 (the tool-script asset class); CR-MDB-115 §S5
  (when a project starts scoping); `contracts/gate-lock.md`.

## Context

Crucible 0.5.0's `pre-merge-gate --scope` runs only the suites a change selects through the project's
`[gate.scope]` map; on rust and Maven it also narrows by the build's unit graph. A map that is too narrow silently
skips tests that matter; one that is too broad saves nothing. Neither shows until a scoped gate runs on a known change
and its `scopeSelection` is read. Crucible 0.5.0 has no selection dry run, so each probe is a real gate, and a probe
expecting a full gate costs a full gate.

Gap analysis and pre-review (2026-12-11), from the clients' `--help`, the manifest and the 0.5.0 release notes:
- every client's `pre-merge-gate` takes `--scope`, `--agent` and `--project-dir`; only python and bun also take
  `--reports` and `--log`. The manifest names the clients `python`, `bun`, `rust` and `mvn`;
- a change is every path differing between the working tree and the merge base of `base` and `HEAD`, plus untracked
  files git does not ignore, so an uncommitted edit in a detached worktree at `base` is a change and needs no commit;
- the `.env` at the project root must carry `CRUCIBLE_PROJECT_KEY`; it is gitignored, so a copy in the worktree is no
  change;
- the hooks do not see the tool's own git calls, and `block-raw-git-flow` allows `git worktree add --detach`;
- a real rust gate takes the repository's gate lock, shared by every worktree.

## User rulings (2026-12-11)

- **R1 — the production board.** Probes run against the board the project declares. Each files a gate milestone with
  no CR; the skill says so and keeps the probe set small.
- **R2 — a temporary detached worktree per probe,** off the map's `base`; never a branch or a commit.
- **R3 — the generated stacks:** python, bun, rust and quarkus/java. Go joins with its stack (CR-MDB-080); arduino and
  eda are deferred, as Crucible defers them.
- **R4 — stdlib Python,** like the other tool scripts.
- **R5 — commit, then probe** (P3). Probing checks a declared map: a draft map is committed to develop as a chore,
  probed, and fixed forward. DN §D26's 2026-12-06 wording is amended to say so.
- **R6 — fixtures from Crucible** (P2). The stub client's envelopes are recorded copies of real 0.5.0 `--scope`
  envelopes, requested in #1848 and received in #1849 (map-based bun; rust with `units` and `ranWhole`; Maven with
  `upstream`; `scope: full`, `all-ignored`; a scoped gate stopped at its lint stage). RED commits them under
  `tests/fixtures/scope-probe/`.
- **R7 — learning a tool by running it** (widened into this CR). Every project's orchestrator and phase agents call an
  axi CLI, a harness extension's tool or an MCP tool directly and follow what it answers; they never read its source, its checkout
  or its installed package directory. It is a top-level rule, placed where every agent that uses tools reads it.

## Scope

### §S1 — The tool, `scripts/scope-probe.py`

Shipped with the tool scripts (deployed to `~/.agents/scripts/`, rendered like them), executable, a python shebang,
stdlib only, encoding its own envelope with the `toon.py` beside it. Its header carries the asset class's
`Owner:` and `Consuming skills: scope-probing` keys.

**Usage:** `scope-probe.py --spec <probes.tsv> [--stack <stack>] [--project-dir DIR] [--agent ID] [--out DIR]
[--only NAME] [-- <gate args>]`.
- `--stack`: `python`, `bun`, `rust`, `quarkus` or `java`. Omitted, the project's `PROJECT_STACKS` decides when it names
  exactly one client among these (`quarkus` and `java` both name `mvn`, so naming both is one client). A stack naming
  only `go`, `arduino` or `eda` is a usage error saying it is not covered.
- The client is the manifest's `clients` entry (`~/.crucible/crucible-clients.json`; `quarkus`/`java` → `mvn`). A
  missing manifest, entry or file is a usage error naming it.
- `--agent` defaults to `WORKFLOW_ORCHESTRATOR`, from the environment, else the project's `.env`.
- `--project-dir` defaults to the git top level of the cwd, and must be that top level: a sub-project directory is a
  usage error.
- `--out` defaults to a new temp directory. `--only` takes one name.
- Arguments after `--` go to every gate. One that repeats a flag the tool owns (`--scope`, `--agent`, `--project-dir`,
  `--reports`, `--log`, `--suites`, `--release`, `--cycle`) is a usage error, whole or abbreviated (any prefix of
  one, as `--x` or `--x=`: the clients accept unambiguous prefixes; added at FIX 438).

**The spec file,** Crucible's format: one probe per line, tab-separated, `#` comments and blank lines skipped:
`<name> <expected> <path> [<path> …]`. `<expected>` is a comma-separated suite list or `FULL:<reason>`, the reason
one of the gate's own (`full-glob`, `unmapped`, `all-ignored`, `no-narrowable-suite`).

**Checks before any probe** (each a usage error, exit 2, naming the cause, before any gate runs):
- a malformed line, a repeated name, an unknown reason, `--only` naming no probe;
- a probe name unsafe as a file name (it names the probe's output files): one holding `/` or NUL, or beginning `.`
  (added at FIX 438);
- a probe path that is absolute, contains `..`, or lies under `.git/`;
- `base` that does not resolve to a commit;
- no `[gate.scope]` table on `base` for python or bun (the gate refuses it too); with a table, an expected suite
  not among its `suites` keys;
- the main tree's `.env` missing, not ignored by git, or with an empty `CRUCIBLE_PROJECT_KEY`.

**Each probe:**
1. `base` starts as `[gate.scope].base` in the `crucible.toml` committed at `HEAD` (`git show HEAD:crucible.toml`),
   default `develop`; the working copy's `crucible.toml` never steers it. When that `base`'s own committed table names
   another `base`, that one is used (corrected at FIX 438).
2. `git worktree add --detach <tmp> <base>`; the main tree's `.env` is copied in. Nothing else is copied or linked
   (no `.venv`, `node_modules` or `target/`).
3. Each path gets one appended line its type tolerates, Crucible's table: `#` for `.py .sh .toml .yml .yaml .txt .cfg
   .ini Makefile`, `//` for `.ts .tsx .js .mjs .rs .java .kt`, `<!-- -->` for `.md .html .xml`, a bare newline for
   `.json` and lockfiles, the tag alone otherwise. A missing path is created with its directories. A path git status
   does not then show as changed makes the probe `ERROR:path-not-a-change <path>`, with no gate run.
4. The gate: `<client> pre-merge-gate --scope --agent <agent> --project-dir <tmp> [gate args]`, plus
   `--reports <out>/<name>.reports --log <out>/<name>.log` on python and bun. Stdout and stderr go to
   `<out>/<name>.envelope` and `<out>/<name>.stderr`. On python, when `PY_CRUCIBLE_PYTHON` is unset and the main tree
   has `.venv/bin/python`, it is set to that interpreter.
5. The answer: the envelope is the stdout from its last line beginning `axi:` to the end. The tool reads its
   `scopeSelection:` block with its own line reader, not the codec: Model B's `toon.py` does not decode the gate's
   quoted suite keys (`"test:unit"[1]: tests/unit/**`) and is not changed. Inside the block it reads `scope`,
   `reason`, and the keys one level under `suites:`, each key's quotes and `[N]` count stripped (`"test:unit"[1]: …`
   and `unit: []` both name a suite; an empty `suites:` names none). `FULL:<reason>` when `scope` is `full`;
   otherwise the suite names, sorted and comma-joined. `units`, `upstream` and `ranWhole` are not read. No
   `scopeSelection:` block is `ERROR:<the envelope's error, else its first warning code>`; a block it cannot read is
   `ERROR:decode: <message>`, the raw envelope kept. The client's exit code and `ok` never decide the answer: a gate
   that fails a stage before any suite (its `tier` then `compile`) or fails its tests still states the selection.
6. The worktree is removed (`git worktree remove --force`, then `git worktree prune`) in a `finally`, also on Ctrl+C.

The tool writes nothing in the main tree; its only trace there is the worktree registration it removes. When the
main tree's `crucible.toml` differs from `base`'s, it warns once that the probes test `base`'s map.

**Output.**
- `<out>/summary.tsv`: a header line, then `probe expected actual verdict secs` per probe; verdicts `MATCH`,
  `MISMATCH`, `ERROR`.
- An AXI envelope on stdout (`toon.encode`): `{verb: scope-probe, ok, probes[N]{probe,expected,actual,verdict,secs},
  matched, mismatched, errors, out, warnings}`. Progress goes to stderr.
- Exit 0 when every probe matches (`ok: true`), 1 when any mismatches or errors, 2 on a usage error, 130 on Ctrl+C
  after cleanup.

User-facing text (`--help`, messages, envelope) names no project and no CR id.

### §S2 — The skill, `scope-probing`

A stack skill (`generator/skills/scope-probing/SKILL.md`), declared in `generator/stack-skills.toml` for `python`,
`bun`, `rust`, `quarkus` and `java`, so `init` and `agents` render it into such a project's `.agents/skills/`, once for
a multi-stack project. It is the orchestrator's skill: no generated definition loads it. It says:
- **When to probe:** after a map is committed or changed on develop (a chore, fixed forward), after tests move between
  suites, and when a module, package or suite appears. Only when no plan cycle is active, under the orchestrator's
  unbound registration, so no probe files under a CR: while a cycle is active the board refuses an unbound run
  (`unattributed-run-refused`), and the tool reports that refusal as `ERROR:`.
- **What to probe:** one probe per suite's own tests, per shared source area, per declared cross-stack coupling, one
  ignored-only change (`FULL:all-ignored`) and one unmapped new path (`FULL:unmapped`). On rust and Maven with no
  table every declared suite is selected, so only `FULL:` probes discriminate; probe what the graph cannot see that a
  `full` glob must cover (`build.rs`, fixtures read across units, resources, CI and config files).
- **Where the probe set lives:** `scope-probes.tsv` at the project root, committed, and matched by an `ignore` glob.
- **Cost:** each probe is a real gate, a `FULL:` probe a full one. Pass `-- --skip-lint --skip-unit-check` (and
  `--skip-check` where the client has it); re-run one probe with `--only`. Rust probes may share one
  `CARGO_TARGET_DIR` (a scoped gate runs no `cargo clean`); a `FULL:` probe cleans it unless `--keep-target` is passed.
- **Safety:** probes run in a temporary worktree and are never pushed. Each files a gate milestone with no CR on the
  project's board. A rust probe waits on, and holds, the repository's gate lock.
- **Reading a MISMATCH:** a missing suite means the map is too narrow (add the glob or the coupling); an extra suite
  means it is too broad; `unmapped` names a path no glob covers; a `full` glob wins over `ignore`.
- **The tool's usage** (§S1), invoked as `~/.agents/scripts/scope-probe.py`, never through `python3` (the registry gate reads `$HOME` in a
  skill as an undeclared key; amended at GREEN 436).

The skill names no project, no CR id and no lean-ctx tool.

### §S3 — The surfaces that list the tool scripts and the stack skills

- **With the tool (cycle 1):** `tests/test_tooling_adoption.py`'s `TOOL_SCRIPT_NAMES`, `SOURCE_EXECUTABLE_NAMES` and its
  `…_eight…` method names; `modelb_axi/deploy.py`'s "eight adopted workflow tools" comment; `AGENTS.md`'s `scripts/`
  row, "(8 adopted + 1 generated)" naming `scope-probe.py`, and its pin in `tests/test_harness_neutral_skills.py`.
- **With the skill (cycle 2):** `generator/stack-skills.toml`; `tests/test_stack_reference_material.py`'s
  `EXPECTED_DECLARATION` and render-per-stack case; `tests/test_skill_frontmatter.py`'s `STACK_SKILLS`;
  `tests/test_stack_skills.py`; the rendered `AGENTS.md` stack line's pin in `tests/test_scaffold.py` (`migrate`
  does not render `AGENTS.md`, so `tests/test_migrate.py` has nothing to pin; corrected at FIX 438).

### §S4 — Learning a tool by running it (R7; a top-level rule for every agent)

**The rule,** one sentence, the same wherever it appears: an axi CLI, a harness extension's tool or an MCP tool is learned by
calling it and following what it answers (its `--help`, and its envelope's `error`, `help[]` and `warnings`); its
source, its checkout and its installed package directory are never read; a tool that is not installed is reported to
the user.

It is placed where every agent that uses tools reads it:
- **the project `AGENTS.md` that `init` renders**, as a top-level rule in its Workflow rules. `migrate` does not
  render `AGENTS.md`: an existing project gets the rule through its agent definitions, which `agents` and `migrate`
  re-render, and its orchestrator through orchestration-common (corrected at FIX 438);
- **every generated agent definition** (`generator/templates/{red,green,verify,fix}.md.tmpl` and
  `general-purpose.tmpl`), in its tool-usage section, re-rendered with `generator/build.py build`;
- **Model B's own `AGENTS.md`** § Runtime/Tooling Preferences;
- **orchestration-common** and **the model-b skill's sub-agent procedure**.

### §S5 — DN §D26 (R5)

DN §D26's 2026-12-06 "Scope probing" bullet is reworded: a project probes a declared map — a draft map is committed to
develop as a chore, probed, and fixed forward.

## Non-goals

- Declaring Model B's own `[gate.scope]` map or scoping its runs (DN §D26, amended 2026-12-06: a later step).
- Go, arduino and eda (R3). A scratch board (R1). A selection dry run (none exists in Crucible 0.5.0).
- Probing a draft map before it is committed (R5).
- Comparing graph `units`: the tool compares suites; units stay in the saved envelope.
- A gate check enforcing R7.

## Acceptance criteria

- **AC1:** against a stub client replaying R6's recorded envelopes, in a temp repo, the tool runs one gate per probe
  with §S1's argv for each of the four clients, in a detached worktree at `base`, the probe's paths changed exactly as
  the table says, and answers MATCH and MISMATCH for a suite list (map-based and graph-based) and for each `FULL:`
  reason. A failing gate's envelope still answers. Tested.
- **AC2:** after every probe, a mismatch, a client failure, a decode failure and an interrupt, no worktree remains and
  the main tree's `HEAD`, branches, index and files are as before. Tested.
- **AC3:** each of §S1's checks before any probe, and a gate arg repeating an owned flag, exits 2 with no gate run,
  naming the cause. `--stack` resolution, including `quarkus`+`java` and an uncovered stack, is tested.
- **AC4:** the envelope and `summary.tsv` carry §S1's fields exactly; exit 0, 1, 2 and 130 as §S1 says; a refusal
  envelope and a path-not-a-change are `ERROR:`; the `crucible.toml` warning appears exactly when the main tree's map
  differs from `base`'s; `PY_CRUCIBLE_PYTHON` is set as §S1 says. Tested.
- **AC5:** the tool deploys with the tool scripts and ships in the wheel. Tested by the existing deploy and wheel gates.
- **AC6:** `init` and `agents` render `scope-probing` once for any project with one of the five stacks, and for no
  other. Tested.
- **AC7:** the rendered project `AGENTS.md` and every generated definition carry §S4's sentence exactly; `build.py
  --check` is clean. Tested on `init`'s output and the rendered definitions.
- **AC8:** §S2, §S5 and §S4's prose surfaces (reviewed); §S3's surfaces carry the new names.

## Cycles

1. **The tool and its inventory (§S1, §S3's first half; AC1–AC5)** — red-green. RED starts once #1848's envelopes are
   in hand.
2. **The skill, its surfaces, the rule and the DN (§S2, §S3's second half, §S4, §S5; AC6–AC8)** — red-green.
3. **VERIFY.**

## Test scope

A new `tests.test_scope_probe`, and:
- `tests.test_stack_skills`, `tests.test_skill_frontmatter`, `tests.test_stack_reference_material`
- `tests.test_tooling_adoption`, `tests.test_tooling_detachment`, `tests.test_deployed_script_rendering`,
  `tests.test_deployed_script_invocation`
- `tests.test_scaffold`, `tests.test_migrate`, `tests.test_installer_stack_selection`,
  `tests.test_harness_neutral_skills`, `tests.test_coverage_gate`
- `tests.test_orchestration_rules_from_crucible`, `tests.test_generator_role_contract`, `tests.test_agent_definition_rules`
- `tests.test_suite_hygiene`, `tests.test_suite_hermeticity`

and every module that reads the tool-script inventory, `generator/stack-skills.toml`, the rendered skills or the
orchestration references. Every test uses a stub client and a temp repo; no test runs a real gate or reaches the board.
