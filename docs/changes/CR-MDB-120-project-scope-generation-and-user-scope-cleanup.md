# CR-MDB-120 — Project-scope generation: stack bundles rendered into the project, and the historical user scope cleaned out at release

**Status:** COMPLETED (plan 271, cycles 346–350; VERIFY 349 passed with nits F1–F4, all fixed by the user's
ruling in FIX cycle 350; pre-merge gate 4968 tests, 12,362 results, 0 failed, 1 pending; empty `HOME` 4968 tests,
12 skips, the home left empty; clean runner 4907 tests, 0 failed, 26 skips; coverage 6458/6990, 92.4%, a drop
the user approved; merge approved by the user 2026-12-07). Spec written 2026-12-07 from the gap analysis, with
the user's three rulings: the user-scope set, the sources staying in `skills-src/`, and the historical
definitions removed by name with a backup.

- **Filed** 2026-12-07 by the user's ruling after CR-MDB-108's merge (PRD D6 and DN §D17 amended the same day).
- **Pre-review: ran.** It was due because the CR changes what the installer writes and removes in the user's
  home, and which skills a project carries. It ran 2026-12-07 (`CR-MDB-120-SPEC-REVIEW`), and its findings P1–P8
  were folded the same day:
  - **P2, P4 and P8 by the user's rulings:** worktrees get the bundles because they are committed; the removal
    runs only for the home target root; CR-MDB-082's seed gains the bundles and the skill freeze.
  - **The rest as the orchestrator's minor corrections.**

**Type:** feature (installer, `init`, `agents`)
**Priority:** P1 — release 1.0.0, wave 2 (board-authoritative: read `queue`).
**Depends on:** CR-MDB-117 (merged).
**Labels:** installer, scaffold, skills, agents, release
**Points:** 8. This is the filing estimate, confirmed at the gap analysis and the pre-review: three behaviour units
(§S1–§S3), each small because existing mechanisms carry most of the weight:

- the installer's prune (CR-MDB-040) removes the moved bundles;
- CR-MDB-085's rendering and ownership rules place them in the project;
- only the removal of the historical definitions is new code.

**Design reference:**

- PRD D6 (amended 2026-12-07: Model B is about the target project);
- DN-multi-harness-deploy-model §D17 (amended 2026-12-07) and §D3 (what the installer may remove);
- CR-MDB-085 (stack skills rendered per project);
- CR-MDB-040 (installer prune);
- CR-MDB-036 §S7 and CR-MDB-023 §S4 (today's stack-scoped bundles);
- CR-MDB-030 §S6 (`.pi/agents/` tracked so every worktree carries them);
- `skills-src/CRUCIBLE-HANDOVER.md` (the imported bundles).

## Context

**The rule** (PRD D6, DN §D17, 2026-12-07): apart from the orchestrator's definition and a few skills every project
shares, Model B's agent definitions and skills are generated into the target project, every time, filtered by its
settings. Only those few ship at user scope, and the 1.0.0 release overwrites or removes the historical user-scope set.

**Measured 2026-12-07:**

- **There is no separate orchestrator definition.** CR-MDB-042 absorbed it into the `model-b` skill, so the
  orchestrator's definition is that skill.
- **The installer deploys the stack-scoped bundles at user scope.** It deploys every `skills-src/` bundle to
  `~/.agents/skills/`. Only the stack-scoped bundles are filtered, by the installer's stack selection
  (`deploy._skill_bundles`, which `deploy_assets` and `deployed_freshness` share):
  - `crucible-report-*` (`deploy.REPORT_BUNDLE_PREFIX`, `report_bundle`);
  - `code-health` for rust (`deploy.STACK_SCOPED_BUNDLES`).

  This machine's `install.toml` records all 15 bundles in its manifest.
- **Only those bundles carry stack facts.** Each `crucible-report-<stack>` is one stack's client surface, and
  `code-health` is rust's. The rest are the shared workflow:
  - `model-b`, `bootstrap`, `shutdown`;
  - `crucible`, a router to its per-stack references;
  - `crucible-register`, `cr-authoring`, `gap-analysis`, `git-workflow`;
  - `chrome-ui-relay`, the global relay that CR-MDB-074's per-project services skill calls.
- **The project already gets stack skills.** CR-MDB-085 renders them (`rust-stack`, `java-stack`, `arduino-stack`)
  from `generator/skills/` into `<project>/.agents/skills/`. Each rendered file carries a marker, and
  `place_skills` never clobbers a hand-modified file.
- **How Pi finds project skills.** Pi discovers `<project>/.agents/skills/` from the working directory up to the
  first `.git`, once the project is trusted (CR-MDB-095).
  - A `.worktrees/<cr>` checkout has its own `.git`, so a sub-agent working in a worktree sees only what that
    checkout contains. `worktree-flow.py start` copies only `.env`.
  - Pi loads the project's skills before the user's. When two share a name it keeps the first and warns, so a
    bundle in both scopes means a warning in every session.
- **The prune removes what a redeploy drops.** `prune_assets` removes every unchanged file the prior manifest
  records and the new one does not, and keeps a hand-modified one with a warning. A user-scope bundle that stops
  being deployed is therefore removed by the next `--reinstall`, with no new code. A plain run after an upgrade
  enters scaffold mode and reports it as `retired` (`_freshness_fields`).
- **The 20 historical definitions in Pi's global agent directory have no owner record.** `$PI_CODING_AGENT_DIR/agents/`,
  else `~/.pi/agent/agents/` (`capabilities.AGENT_DIR_ENV`), holds Model B's 5 stacks × 4 roles definitions. They
  were hand-made on 2026-09-23 and carry no marker. DN §D17 consequence 3 left them in place, and no manifest
  records them, so no prune reaches them. The same directory holds `inbox-analyst.md`, which is not Model B's
  (DN §D3).
- **DN §D3 forbids removal by name.** It says "a file absent from the manifest is not Model B's … removal is only
  ever of a file this installer itself previously wrote". The user's ruling below is an exception to that rule,
  for this historical set only.
- **The PRD still says skills are shared at user scope.** §1's "Skills are SHARED USER-SCOPE (user directive
  2026-07-20)" is superseded for the stack bundles by the D6 amendment of 2026-12-07.
- **Model B's own sub-agents in worktrees do not load `skills-src/`.** That path is named only in Model B's
  untracked `.pi/settings.json`, so those sub-agents rely on the user-scope `crucible-report-python` today.

**The user's rulings (2026-12-07):**

1. **The user-scope set** is the workflow set:
   - `model-b` (the orchestrator's definition);
   - `bootstrap`, `shutdown`;
   - `crucible`, `crucible-register`;
   - `cr-authoring`, `gap-analysis`, `git-workflow`;
   - `chrome-ui-relay`.

   Per project:
   - `crucible-report-<stack>` for each of the project's stacks;
   - `code-health` for rust;
   - the existing stack skills.
2. **The sources stay in `skills-src/`.** A declaration names each per-project bundle and its stacks. The
   `crucible-report-*` sources stay where `CRUCIBLE-HANDOVER.md` and Crucible's doc-sync maintain them.
3. **The historical definitions are removed by name, with a backup**, each removal reported, no other name ever
   touched (gap analysis).
4. **The rendered bundles are committed, so worktrees carry them,** like `.pi/agents/` (CR-MDB-030 §S6).
   - Model B renders and commits its own.
   - CR-MDB-094 later decides how every rendered file reaches worktrees.

   (Pre-review P2.)
5. **The removal runs only for the home target root,** or where `PI_CODING_AGENT_DIR` is set explicitly
   (pre-review P4).
6. **CR-MDB-082's seed gains the per-project bundles and the skill-freeze refresh** for an existing project
   (pre-review P8).

## Scope

### §S1 — The installer deploys only the user-scope set

1. **One declaration names the per-project bundles and their stacks:**
   - each `crucible-report-<stack>`, for the stacks that `deploy.report_bundle` maps to it (quarkus and java
     share `-java`);
   - `code-health`, for rust.

   It replaces `REPORT_BUNDLE_PREFIX` / `STACK_SCOPED_BUNDLES` as the filter inside `_skill_bundles`, so
   `deploy_assets` and `deployed_freshness` both follow it. The installer and the renderer read it. Where it lives,
   beside `generator/stack-skills.toml` or as a table in it, is GREEN's choice within this constraint: the
   sources stay in `skills-src/`.
2. **The installer deploys every other `skills-src/` bundle, and never a declared one,** whatever stacks are
   selected. The installer's stack selection still scopes the toolchain probes.
3. **A `--reinstall` removes the moved bundles from `~/.agents/skills/`** through the existing prune: an unchanged
   one is removed. A hand-modified one is kept, and its warning says that the project's rendered copy now takes
   precedence and that the two names collide. A plain run after the upgrade lists the moved bundles as `retired`,
   with the `--reinstall` re-run. No new prune code.

### §S2 — `init` and `agents` render the per-project bundles

1. **What is rendered.** `init` and `agents` render each declared bundle of the project's stacks, the whole bundle
   with its `references/` if it has any, into `<project>/.agents/skills/<name>/`. The renderer reads these sources
   from `<asset-root>/skills-src/`. They use CR-MDB-085's markers and ownership rules: a marked file is Model B's,
   a hand-modified one is skipped unless `--force-managed`, and an unmarked one is never written.
2. **A project whose stacks name no declared bundle** gets none of them.
3. **The rendered bundles are committed** (ruling 4).
   - `init` includes them in its first commit, as it does `.pi/agents/`.
   - `agents` writes them for the project to commit, and its report names them.
   - The project's `.gitignore` does not ignore them.
4. **The skill freeze.** `init`'s `AGENTS.md` skill freeze names each stack's report bundle (and `code-health` for
   rust) beside its stack skill, through the same clause CR-MDB-085 added (`_stack_skill_clause`). For an existing
   project the freeze is refreshed by CR-MDB-082's `migrate` (ruling 6). The ontology line keeps naming
   `~/.agents/skills/model-b/SKILL.md`, which is user scope.

### §S3 — The installer removes the historical definitions

1. **The set is frozen.** It is the historical 1.0.0 set: `<stack>-<role>-agent.md` for the stacks `arduino`,
   `bun`, `python`, `quarkus` and `rust` × the roles `red`, `green`, `verify` and `fix`, the 20 names measured on
   2026-12-07. It is a constant, not derived from `generator/stacks/`, so a later stack's names are never removed.
2. **Where and when** (ruling 5). The step acts on Pi's global agent directory: `$PI_CODING_AGENT_DIR/agents/`,
   else `~/.pi/agent/agents/`.
   - It runs on an installer run only when the target root resolves to the home directory, or when
     `PI_CODING_AGENT_DIR` is set explicitly.
   - It runs after the deploy and the prune succeed, and before `install.toml` is written.
   - A missing agent directory means nothing to remove: no warning, and the directory is never created.
3. **The backup comes first.** Each named file is first copied into a new per-run backup directory under
   `MODELB_HOME`, named so that no run overwrites an earlier one, and then removed.
   - A symlink is backed up as a link and removed as a link, never its target.
   - A file that cannot be backed up is kept: the run warns, and `ok` and the exit code are unchanged.
4. **The report.** The installer's envelope carries the removed names, the kept names and the backup directory
   (fields such as `historical_removed`, `historical_kept` and `historical_backup`; GREEN fixes the names).
   The interactive installer's plan, shown before "Proceed?", lists the files it will remove.
5. **What is left alone.** No other file in that directory is read, moved or removed (`inbox-analyst.md` among
   them), and the directory itself is never removed.
6. **Idempotent.** A second run finds nothing to remove and reports nothing.
7. **A plain run after the upgrade** (scaffold mode) also reports any historical definitions still present, with
   the `--reinstall` re-run that removes them.
8. **After the release,** a project gets its agents from its own `.pi/agents/`, rendered by `init`, `agents` or
   CR-MDB-082's `migrate`. The release notice prescribes the order: `--reinstall` first, then `agents` or
   `migrate` in each project. Until then, a project without its own copy has no report bundle and no agents
   (PRD D6, notices per release).

### §S4 — Docs and guards

1. **Docs, and the lines the change makes false:**
   - `docs/install-guide.md`:
     - what the installer deploys at user scope;
     - what `init` and `agents` render per project, and that it is committed;
     - that the installer removes the historical definitions with a backup;
     - the upgrade order.

     `pi-package/README.md` is regenerated from it.
   - `skills-src/CRUCIBLE-HANDOVER.md`: the imported report bundles are rendered per project, not deployed.
   - `skills-src/crucible/SKILL.md`'s routing note, and the first line of each of its `references/*.md`: these
     say the bundle is "deployed by the modelb-axi installer". They now say where a project's copy lives.
   - `modelb_axi/cli.py`'s `--stacks` help: the selection now scopes the toolchain probes only.
   - `modelb_axi/preflight.py`'s Crucible warning and `modelb_axi/requirements.py`'s `asset_families`, wherever
     they name the report bundles as installer-deployed.
   - `scripts/rust-code-health.py`'s header ("deployed with the rust stack").
   - Model B's `AGENTS.md`: the `skills-src/` row, and the "confirm destructive operations" note for the removal.
2. **Model B's own repository** (ruling 4). Model B renders `crucible-report-python` into its own
   `.agents/skills/` and commits it, so its worktree sub-agents load it. After the merge, the orchestrator narrows
   the machine-local `.pi/settings.json` to `skills-src/`'s user-scope bundles, so no name loads twice. It then
   checks that a session in the main checkout and a sub-agent in a `.worktrees/<cr>` checkout each load
   `crucible-report-python` once.
3. **Guards** that pin the old deploy set, the old filter constants or the user-scope report bundles move with
   the change. The modules include:
   - `test_installer_assets`, `test_installer_correctness`, `test_installer_prune`, `test_installer_stack_selection`;
   - `test_deployed_asset_freshness`;
   - `test_code_health_skill`, `test_stack_skills`, `test_crucible_skill`, `test_skills_handover`;
   - `test_client_path_anchoring`, `test_chrome_ui_relay_skill`, `test_gap_analysis_bundle`;
   - `test_worktree_layout_and_bundles`, `test_skill_bundle_guards`;
   - `test_scaffold`, `test_install_guide`, `test_pi_package`.

   Per PRD D6 (2026-12-06), a guard on code or data is loosened to the behaviour, and a guard on prose is removed,
   not rewritten.

## Acceptance criteria

- **AC1 (§S1).** An installer run into a sandboxed target root, for any stack selection:
  - deploys each user-scope bundle;
  - deploys no `crucible-report-*` and no `code-health`.

  Over a prior manifest that recorded `crucible-report-python` and `code-health`:
  - a plain run lists them as `retired`, with the `--reinstall` re-run;
  - a `--reinstall` removes them when unchanged, and keeps a hand-modified one with a warning.
- **AC2 (§S2.1–§S2.3).** `init` and `agents` for a project with the python and rust stacks render
  `crucible-report-python`, `crucible-report-rust`, `code-health` and the rust stack skill into
  `<project>/.agents/skills/`, each with a marker. A python-only project gets no `code-health`.
  - `init`'s first commit tracks the rendered bundles, and the project's `.gitignore` does not ignore them.
  - A re-run leaves a hand-modified rendered file in place, unless `--force-managed`.
  - A re-run never writes over an unmarked file.
- **AC3 (§S2.4).** The skill freeze of the `AGENTS.md` that `init` writes for a python project names
  `crucible-report-python`.
- **AC4 (§S3).** Sandboxed, with `PI_CODING_AGENT_DIR` set to a directory holding `python-red-agent.md`,
  `rust-verify-agent.md` (a symlink), `inbox-analyst.md`, `my-own-agent.md` and `eda-red-agent.md`, an installer
  run:
  - removes the two Model B names, removing the symlink and not its target;
  - leaves the other three byte-identical;
  - leaves both in a new backup directory under `MODELB_HOME`;
  - reports the removed names and the backup directory in its envelope.

  Also:
  - A second run removes and reports nothing, and leaves the first backup unchanged.
  - A run with a `--target-root` other than the home and `PI_CODING_AGENT_DIR` unset touches no agent directory.
  - A missing agent directory is neither created nor warned about.
  - A file that cannot be backed up is kept, with a warning, and the run still succeeds.
  - A plain run over an existing `install.toml` (scaffold mode), with a historical definition present, reports
    it with the `--reinstall` re-run and removes nothing.
- **AC5 (§S4) — reviewed, not tested** (PRD D6 2026-12-06).
  - The docs and lines §S4.1 lists say what it says.
  - `pi-package/README.md` is regenerated, and its byte-match module passes.
  - §S4.2's check passes: the orchestrator's check after the merge.

**Test shape (PRD D6, 2026-12-06):** behaviour through the installer flow and `init`/`agents` in sandboxed roots.
A test checks presence and absence, never an exact list of bundles or a sentence of prose. The frozen name set of
§S3.1 is data the behaviour tests exercise, not a list a test pins.

## Non-goals

- **`migrate` re-rendering an existing project's bundles and refreshing its skill freeze:** CR-MDB-082, whose seed
  item 6 records it (ruling 6).
- **Gitignoring rendered files and copying them into worktrees:** CR-MDB-094. Until it merges, the bundles are
  committed (ruling 4).
- **An installer `--dry-run`** (pre-review P1). The installer has none, and none is added: the interactive plan
  and the envelope report the removal.
- **CR-MDB-074's project type and services skill** (release 1.1.0).
- **Amendments made by a develop chore at merge:**
  - the PRD §1 "Skills are SHARED USER-SCOPE" line;
  - DN §D17's table row and its consequence 4;
  - DN §D3, recording the exception for the frozen historical set.

## Cycle plan

| # | Cycle | Kind | Covers |
| --- | --- | --- | --- |
| 1 | The installer deploys only the user-scope set (§S1) | red-green | AC1 |
| 2 | `init` and `agents` render the per-project bundles (§S2) | red-green | AC2, AC3 |
| 3 | The historical definitions removed, backed up (§S3) | red-green | AC4; AC5's docs at GREEN |
| 4 | Verify | verify | AC1–AC5 |
