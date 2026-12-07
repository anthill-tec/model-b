# CR-MDB-120 — Project-scope generation: stack bundles rendered into the project, and the historical user scope cleaned out at release

**Status:** PENDING — spec written 2026-12-07 from the gap analysis, with the user's three rulings: the user-scope
set, the sources staying in `skills-src/`, and the historical definitions removed by name with a backup.

- **Filed** 2026-12-07 by the user's ruling after CR-MDB-108's merge (PRD D6 and DN §D17 amended the same day).
- **Pre-review: due.** The CR changes what the installer writes and removes in the user's home, and which skills a
  project carries.

**Type:** feature (installer, `init`, `agents`)
**Priority:** P1 — release 1.0.0, wave 2 (board-authoritative: read `queue`).
**Depends on:** CR-MDB-117 (merged).
**Labels:** installer, scaffold, skills, agents, release
**Points:** 8. This is the filing estimate, confirmed at the gap analysis: three behaviour units (§S1–§S3), each
small because existing mechanisms carry most of the weight:

- the installer's prune (CR-MDB-040) removes the moved bundles;
- CR-MDB-085's rendering and ownership rules place them in the project;
- only the removal of the historical definitions is new code.

**Design reference:**

- PRD D6 (amended 2026-12-07: Model B is about the target project);
- DN-multi-harness-deploy-model §D17 (amended 2026-12-07);
- CR-MDB-085 (stack skills rendered per project);
- CR-MDB-040 (installer prune);
- CR-MDB-036 §S7 and CR-MDB-023 §S4 (today's stack-scoped bundles);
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
  (`deploy._skill_bundles`):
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
  from `generator/skills/` into `<project>/.agents/skills/`. Pi discovers that directory from the working directory
  up to the repository root, once the project is trusted (CR-MDB-095). Each rendered file carries a marker, and
  `place_skills` never clobbers a hand-modified file.
- **Name collisions.** When two skills share a name, Pi keeps the first discovered and warns (Pi's `docs/skills.md`),
  so a bundle must never sit in both scopes.
- **The prune removes what a redeploy drops.** `prune_assets` removes every unchanged file the prior manifest
  records and the new one does not, and keeps a hand-modified one with a warning. A user-scope bundle that stops
  being deployed is therefore removed by the next installer run, with no new code.
- **The 20 historical definitions in Pi's global agent directory have no owner record.** `$PI_CODING_AGENT_DIR/agents/`,
  else `~/.pi/agent/agents/` (`capabilities.AGENT_DIR_ENV`), holds Model B's 5 stacks × 4 roles definitions. They
  were hand-made on 2026-09-23 and carry no marker. DN §D17 consequence 3 left them in place, and no manifest
  records them, so no prune reaches them. The same directory holds `inbox-analyst.md`, which is not Model B's
  (DN §D3).
- **The PRD still says skills are shared at user scope.** §1's "Skills are SHARED USER-SCOPE (user directive
  2026-07-20)" is superseded for the stack bundles by the D6 amendment of 2026-12-07.

**The user's rulings (2026-12-07, at this gap analysis):**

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
2. **The sources stay in `skills-src/`.** A declaration names each per-project bundle and its stacks, so the
   `crucible-report-*` sources stay byte-faithful to Crucible and `CRUCIBLE-HANDOVER.md`'s paths hold.
3. **The historical definitions are removed by name, with a backup.** Exactly the names of Model B's generated
   stack × role set are removed, each after a copy to a backup under `MODELB_HOME`, and each removal is reported.
   No other name is touched.

## Scope

### §S1 — The installer deploys only the user-scope set

1. **One declaration names the per-project bundles and their stacks:**
   - each `crucible-report-<stack>`, for the stacks that `deploy.report_bundle` maps to it (quarkus and java
     share `-java`);
   - `code-health`, for rust.

   It is read by both the installer and the renderer, and replaces `REPORT_BUNDLE_PREFIX` /
   `STACK_SCOPED_BUNDLES` as the filter. Where it lives, beside `generator/stack-skills.toml` or as a table in it,
   is GREEN's choice within this constraint: the sources stay in `skills-src/`.
2. **The installer deploys every other `skills-src/` bundle, and never a declared one,** whatever stacks are
   selected. The installer's stack selection still scopes the toolchain probes.
3. **A re-run removes the moved bundles from `~/.agents/skills/`** through the existing prune: an unchanged one is
   removed, and a hand-modified one is kept and warned about. No new prune code.

### §S2 — `init` and `agents` render the per-project bundles

1. **What is rendered.** `init` and `agents` render each declared bundle of the project's stacks, the whole bundle
   with its `references/` if it has any, into `<project>/.agents/skills/<name>/`. They use CR-MDB-085's markers and
   ownership rules: a marked file is Model B's, a hand-modified one is skipped unless `--force-managed`, and an
   unmarked one is never written.
2. **A project whose stacks name no declared bundle** gets none of them.
3. **The skill freeze.** The project's `AGENTS.md` skill freeze names each stack's report bundle (and `code-health`
   for rust) beside its stack skill, through the same clause CR-MDB-085 added (`_stack_skill_clause`).
4. **The ontology line.** The `AGENTS.md` ontology line keeps naming `~/.agents/skills/model-b/SKILL.md`, which is
   user scope.

### §S3 — The installer removes the historical definitions

1. **Which files.** On every installer run, each file in Pi's global agent directory (`$PI_CODING_AGENT_DIR/agents/`,
   else `~/.pi/agent/agents/`) whose name is one of Model B's generated stack × role definitions is handled.
   Those names are the `<stack>-<role>-agent.md` names the generator renders for `generator/stacks/` × the four
   roles.
2. **How each is removed.** The file is first copied to a backup directory under `MODELB_HOME`, then removed. The
   run reports each removal and the backup's path. A file that cannot be backed up is not removed: the run warns
   and goes on.
3. **What is left alone.** No other file in that directory is read, moved or removed (`inbox-analyst.md` among
   them), and the directory itself is never removed.
4. **A second run** finds nothing to remove and reports nothing. A `--dry-run` writes nothing and removes nothing.
5. **After the release,** a project gets its agents from its own `.pi/agents/`, rendered by `init`, `agents` or
   CR-MDB-082's `migrate`. The release notice says so (PRD D6, notices per release).

### §S4 — Docs and guards

1. **Docs.**
   - `docs/install-guide.md` says what the installer deploys at user scope, what `init`/`agents` render per
     project, and that the installer removes the historical definitions with a backup. `pi-package/README.md` is
     regenerated from it.
   - `skills-src/CRUCIBLE-HANDOVER.md` says the imported report bundles are rendered per project, not deployed.
   - Model B's `AGENTS.md` (the `skills-src/` row) follows.
2. **Guards** that pin the old deploy set, the old filter constants or the user-scope report bundles move with
   the change. The modules include `test_installer_assets`, `test_installer_correctness`, `test_installer_prune`,
   `test_installer_stack_selection`, `test_code_health_skill`, `test_stack_skills`,
   `test_worktree_layout_and_bundles`, `test_skill_bundle_guards`, `test_scaffold`, `test_install_guide` and
   `test_pi_package`. Per PRD D6 (2026-12-06), a guard on code or data is loosened to the behaviour, and a guard on
   prose is removed, not rewritten.

## Acceptance criteria

- **AC1 (§S1).** An installer run into a sandboxed target root, for any stack selection:
  - deploys each user-scope bundle;
  - deploys no `crucible-report-*` and no `code-health`.

  A re-run over a prior manifest that recorded `crucible-report-python` and `code-health`:
  - removes them when unchanged;
  - keeps a hand-modified one and warns.
- **AC2 (§S2).** `init` and `agents` for a project with the python and rust stacks render
  `crucible-report-python`, `crucible-report-rust`, `code-health` and the rust stack skill into
  `<project>/.agents/skills/`, each with a marker. A python-only project gets no `code-health`. A re-run:
  - leaves a hand-modified rendered file in place, unless `--force-managed`;
  - never writes over an unmarked file.
- **AC3 (§S2.3).** The skill freeze of a python project's `AGENTS.md` names `crucible-report-python`.
- **AC4 (§S3).** In a sandboxed `PI_CODING_AGENT_DIR` holding `python-red-agent.md`, `rust-verify-agent.md`,
  `inbox-analyst.md` and `my-own-agent.md`, an installer run:
  - removes the two Model B names and leaves the other two byte-identical;
  - leaves byte-identical copies of both in a backup under `MODELB_HOME`;
  - reports both removals.

  A second run removes and reports nothing. A `--dry-run` changes nothing. A file that cannot be backed up is kept,
  with a warning.
- **AC5 (§S4) — reviewed, not tested** (PRD D6 2026-12-06). The install guide, `CRUCIBLE-HANDOVER.md` and
  Model B's `AGENTS.md` say what §S4.1 lists. `pi-package/README.md` is regenerated, and its byte-match module
  passes.

**Test shape (PRD D6, 2026-12-06):** behaviour through the installer flow and `init`/`agents` in sandboxed roots.
A test checks presence and absence, never an exact list of bundles or a sentence of prose.

## Non-goals

- **`migrate` re-rendering an existing project's bundles:** CR-MDB-082. Its seed already covers the agent
  definitions and the rendered sections; its gap analysis adds the per-project bundles.
- **Model B's own repository.** Its sessions load `skills-src/` through the machine-local `.pi/settings.json`
  (PRD D6, 2026-12-07), so no rendered bundle is committed into Model B by this CR. After the merge, the
  orchestrator checks that its sessions see no duplicate skill names.
- **CR-MDB-074's project type and services skill** (release 1.1.0).
- **The PRD §1 "Skills are SHARED USER-SCOPE" line and DN §D17's table row:** amended by a develop chore at merge.

## Cycle plan

| # | Cycle | Kind | Covers |
| --- | --- | --- | --- |
| 1 | The installer deploys only the user-scope set (§S1) | red-green | AC1 |
| 2 | `init` and `agents` render the per-project bundles (§S2) | red-green | AC2, AC3 |
| 3 | The historical definitions removed, backed up (§S3) | red-green | AC4; AC5 at GREEN |
| 4 | Verify | verify | AC1–AC5 |
