# CR-MDB-116 — Model B's own test modules never edit `sys.path` (Crucible 0.4.0's python tier dispatch)

**Status:** VOIDED 2026-12-07 → a chore, by the user's ruling at its gap analysis.

- **Why a chore:** the work touches only `tests/`, and PRD D6 (2026-11-27) says a standalone refactor of
  existing tests is a chore. It is done on develop by the python red agent with a chore brief, under the
  `test(chore)` scope.
- **Gap analysis measured six modules, not eight:**
  - `test_ambient_manifest_discovery`, `test_ambient_status_contract`, `test_hooks`, `test_installer_assets`,
    `test_toon_codec` and `test_worktree_flow_dbless` each insert the repository root. The client's working
    directory already puts that on `sys.path`, so each edit is redundant.
  - In `test_suite_hermeticity` and `test_tooling_detachment`, `sys.path` appears only in fixture text or in
    a program a separate interpreter runs, so they stay. So does the interpreter stub in `tests/_helpers.py`.

Filed 2026-11-30 as a seed by the user's ruling at CR-MDB-108's gap analysis: CR-MDB-108's scope item 2, Model
B's own suite conforming to Crucible's #1619 A3, split out of it.
**Type:** refactor (Model B's own test suite)
**Priority:** P2 — release 1.0.0, wave 2, right after CR-MDB-108 (board-authoritative: read `queue`).
**Depends on:** CR-MDB-108 (it states the rule in the python stack's material).
**Labels:** tests, python, crucible
**Design reference:** CR-MDB-108 (the python tier dispatch); Crucible's #1619 item A3 and #1622 (CR-CRU-261);
PRD-model-b-rationalization D6 (2026-11-20: a refactor of existing tests may run as a refactor cycle without
RED, on the user's grant before `plan-file`; 2026-11-27: a standalone test refactor is a chore, by the red
agent with a chore brief).

## Context

Crucible 0.4.0's gate runs a project's python tier directory as that tier's verb without `-t`, so a test module
imports the project's own test package and never puts its own directory on `sys.path`. The user ruled
(2026-11-21) that Model B's own suite conforms too. Eight modules edit `sys.path` today:
`test_ambient_manifest_discovery`, `test_ambient_status_contract`, `test_hooks`, `test_installer_assets`,
`test_suite_hermeticity`, `test_tooling_detachment`, `test_toon_codec`, `test_worktree_flow_dbless`.

## Scope (seed)

1. **Each of the eight modules imports what it needs without editing `sys.path`:** through the `tests`
   package, the installed package, or `importlib` loading a file by path where the module under test is a script
   with no package (hook scripts, `scripts/*.py`).
2. **No test's meaning changes;** every test that passes today still passes, and no assertion is weakened.

## To measure at gap analysis

- What each module puts on `sys.path` and why (CR-MDB-108's inventory lists it).
- Whether this runs as a chore (a standalone test refactor, PRD D6 2026-11-27) rather than a CR; if it stays a
  CR, the refactor cycle without RED needs the user's grant before `plan-file`.
- The score (3 points filed) and the behaviour units.
