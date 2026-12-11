# CR-MDB-119 — Scope probing: a tool and a per-project skill that check a `[gate.scope]` map against the real scoped gate

**Status:** PENDING. Filed 2026-12-06 as a seed by the user's ruling on Crucible's #1839 §4. Specified 2026-12-11 from
the gap analysis and the user's rulings R1–R4. Pre-review: due — it adds a deployed tool script that drives another
project's client surface and a rendered skill, and its gap analysis needed the user's rulings.
**Type:** feature (a tool script, a stack skill, the stack-skill declaration)
**Priority:** P1 — release 1.0.0, wave 2, after CR-MDB-115 (the board is authoritative: read `queue`).
**Points:** 8 (user, 2026-12-06).
**Depends on:** CR-MDB-115 (merged: when a project starts scoping). Off the board: Crucible 0.5.0 installed locally
(`[gate.scope]`, `pre-merge-gate --scope`, `scopeSelection`).
**Labels:** gate, scope, skills, generator, scripts, crucible

**Design reference:**
- DN-multi-harness-deploy-model §D26, amended 2026-12-06.
- Crucible's #1839 §4 (the recommendation, its reference `scope-probe.sh` and probe set) and §6.
- CR-MDB-085 (stack skills rendered per project); CR-MDB-022 §S4 (the tool-script asset class); CR-MDB-115 §S5
  (when a project starts scoping).

## Context

Crucible 0.5.0's `pre-merge-gate --scope` runs only the suites a change selects through the project's
`[gate.scope]` map; on rust and Maven it also narrows by the build's unit graph. A map that is too narrow silently
skips tests that matter; one that is too broad saves nothing. Neither shows until a scoped gate is run on a known
change and its `scopeSelection` is read. Crucible 0.5.0 has no selection dry run, so each probe is a real gate: a
probe expecting a full gate costs a full gate.

Gap analysis (2026-12-11):
- every installed client's `pre-merge-gate` takes `--scope` and `--project-dir`; the manifest
  `~/.crucible/crucible-clients.json` names the clients `python`, `bun`, `rust` and `mvn`;
- the change a scoped gate measures is every path differing between the working tree and the merge base of `base`
  and `HEAD`, plus untracked files git does not ignore, so an uncommitted edit in a detached worktree at `base` is
  a change and needs no commit;
- Crucible's reference script branches and commits in the main tree per probe; Model B's branch rules and its
  `block-raw-git-flow` hook allow a detached worktree, which touches no branch.

## User rulings (2026-12-11)

- **R1 — the production board.** Probes run against the board the project declares, as every Model B run does.
  Each probe files a gate milestone with no CR; the skill says so and keeps the probe set small.
- **R2 — a temporary detached worktree per probe,** off the map's `base`, never a branch or a commit.
- **R3 — the generated stacks:** python, bun, rust and quarkus/java. Go joins with its stack (CR-MDB-080); arduino
  and eda are deferred, as Crucible defers them.
- **R4 — stdlib Python,** like the other tool scripts.

## Scope

### §S1 — The tool, `scripts/scope-probe.py`

Shipped with the tool scripts (deployed to `~/.agents/scripts/`, rendered like them), stdlib only, decoding
envelopes with the `toon.py` beside it.

**Usage:** `scope-probe.py --spec <probes.tsv> [--stack <stack>] [--project-dir DIR] [--agent ID] [--out DIR]
[--only NAME] [-- <gate args>]`.
- `--stack`: one of `python`, `bun`, `rust`, `quarkus`, `java`. Omitted, the project's `PROJECT_STACKS` decides when
  it names exactly one of these; otherwise a usage error.
- The client is the manifest's `clients` entry for the stack (`quarkus` and `java` → `mvn`). A missing manifest,
  entry or file is an error naming it.
- `--agent` defaults to `WORKFLOW_ORCHESTRATOR`, read from the environment, else the project's `.env`.
- `--project-dir` defaults to the git top level of the cwd. `--out` defaults to a new temp directory.
- Arguments after `--` are passed to every gate (for example `--python`).

**The spec file,** Crucible's format: one probe per line, tab-separated, `#` comments and blank lines skipped:
`<name> <expected> <path> [<path> …]`. `<expected>` is a comma-separated suite list or `FULL:<reason>`, the reason one
of the gate's own (`full-glob`, `unmapped`, `all-ignored`, `no-narrowable-suite`). A malformed line, a repeated name
or an unknown reason is a usage error before any probe runs.

**Each probe:**
1. `base` is `[gate.scope].base` from the project's `crucible.toml`, default `develop`. With no `[gate.scope]` table on
   python or bun, the tool refuses before any probe, as the gate would.
2. `git worktree add --detach <tmp> <base>`. The project's `.env` is copied in (it is gitignored, so it is no change).
3. Each path gets one appended line its type tolerates, Crucible's table: `#` for `.py .sh .toml .yml .yaml .txt .cfg
   .ini Makefile`, `//` for `.ts .tsx .js .mjs .rs .java .kt`, `<!-- -->` for `.md .html .xml`, a bare newline for
   `.json` and lockfiles, the tag alone otherwise. A path that does not exist is created, with its directories.
4. `<client> pre-merge-gate --scope --agent <agent> --project-dir <tmp> --reports <out>/<name>.reports --log
   <out>/<name>.log [gate args]`, stdout and stderr to `<out>/<name>.envelope` and `<out>/<name>.stderr`.
5. The actual answer, from the envelope's `scopeSelection`: `FULL:<reason>` when its `scope` is `full`, else its
   selected suites, sorted and comma-joined. An envelope with no `scopeSelection` (a refusal) is `ERROR:<first
   warning or error>`.
6. The worktree is removed (`git worktree remove --force`, then `git worktree prune`), in a `finally`, also on
   Ctrl+C.

The main tree, its index and its branches are never touched, so its state does not matter. The tool reads the map
**as committed on `base`**; when the main tree's `crucible.toml` differs from `base`'s, it warns once that the probes
test `base`'s map.

**Output.** `<out>/summary.tsv` (`probe expected actual verdict secs`), and an AXI envelope on stdout: `probes`
(that table), `matched`, `mismatched`, `out`. Human progress goes to stderr. Exit 0 when every probe matches, 1 when
any mismatches or errors, 2 on a usage error.

### §S2 — The skill, `scope-probing`

A stack skill (`generator/skills/scope-probing/SKILL.md`), declared in `generator/stack-skills.toml` for `python`,
`bun`, `rust`, `quarkus` and `java`, so `init` and `agents` render it into such a project's `.agents/skills/`. It says:
- **When to probe:** after writing or changing `[gate.scope]`, after moving tests between suites, and when a module,
  package or suite appears. Never during a cycle: the board refuses an unattributed run while one is active.
- **What to probe:** one probe per suite's own tests, per shared source area, per declared cross-stack coupling, one
  ignored-only change (`FULL:all-ignored`) and one unmapped new path (`FULL:unmapped`). On rust and Maven, one probe
  per thing the graph cannot see that a `full` glob must cover (`build.rs`, fixtures read across units, resources,
  CI and config files).
- **Where the probe set lives:** `scope-probes.tsv` at the project root, committed, and listed in `ignore`.
- **Cost:** each probe is a real gate, and a `FULL:` probe a full one. Use `--only` to re-run one probe.
- **Safety:** probes run in a temporary worktree and are never pushed. Each files a gate milestone with no CR on the
  project's board.
- **Reading a MISMATCH:** a suite missing means the map is too narrow (add the glob or the coupling); an extra suite
  means it is too broad; `unmapped` names a path no glob covers; `ignore` never beats `full`, and a `full` glob wins.
- **The tool's usage** (§S1), invoked from `~/.agents/scripts/`.

Shipped text names no project and no CR id.

### §S3 — The surfaces that list the tool scripts and stack skills

`AGENTS.md`'s `scripts/` row (eight adopted, one generated) and `generator/` row, `deploy.py`'s tool count, and every
registry-name or inventory gate that lists the tool scripts or the stack skills, updated to include them.

## Non-goals

- Declaring Model B's own `[gate.scope]` map or scoping its runs (PRD D6: a later step, after this CR).
- Go, arduino and eda (R3).
- A scratch board (R1), or a selection dry run (none exists in Crucible 0.5.0).
- Comparing graph `units`: the tool compares suites; units appear in the saved envelope.

## Acceptance criteria

- **AC1:** for a spec of map-based probes against a stub client, the tool runs one gate per probe with §S1's argv in
  a detached worktree at `base`, the probe's paths changed exactly as the table says, and reports MATCH and MISMATCH
  correctly for a suite list and for each `FULL:` reason. Tested in a temp repo with a stub client logging its argv
  and cwd state.
- **AC2:** after every probe, a mismatch, a client failure and an interrupt, no worktree remains, and the main tree's
  `HEAD`, branches, index and files are unchanged. Tested.
- **AC3:** the usage errors (`--stack` unresolvable, a missing client, a malformed spec line, a repeated name, an
  unknown reason, no `[gate.scope]` on python/bun) exit 2 before any gate runs, naming the cause. Tested.
- **AC4:** the envelope and `summary.tsv` carry §S1's fields exactly; exit 0/1 as §S1 says; a refusal envelope is
  `ERROR:`. The `crucible.toml` warning is printed when the main tree's map differs from `base`'s. Tested.
- **AC5:** the tool deploys with the tool scripts and ships in the wheel. Tested by the existing deploy and wheel
  gates.
- **AC6:** `init` and `agents` render `scope-probing` for each of the five stacks and for no other. Tested.
- **AC7:** §S2's content and §S3's surfaces (reviewed).

## Cycles

1. **The tool (§S1; AC1–AC5)** — red-green.
2. **The skill and the surfaces (§S2, §S3; AC6, AC7)** — red-green.
3. **VERIFY.**

## Test scope

A new `tests.test_scope_probe`, and:
- `tests.test_stack_skills`, `tests.test_skill_frontmatter`, `tests.test_stack_reference_material`
- `tests.test_tooling_adoption`, `tests.test_tooling_detachment`, `tests.test_deployed_script_rendering`,
  `tests.test_deployed_script_invocation`
- `tests.test_scaffold`, `tests.test_harness_neutral_skills`
- `tests.test_suite_hygiene`, `tests.test_suite_hermeticity`

and every module that reads the tool-script inventory, `generator/stack-skills.toml` or the rendered skills. Every
test uses a stub client and a temp repo; no test runs a real gate or reaches the board.
