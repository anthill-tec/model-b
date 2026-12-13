# CR-MDB-126 — Release fix: the CLI help says what the verbs do, and the npm package README says what it is

**Status:** COMPLETED (plan 298, cycles 462–463; VERIFY 463 APPROVE, no findings; pre-merge gate on
`release/1.0.0` 6025 tests, 17,046 results, 0 failed, 1 skip; coverage 9970/10718, 93.0%; approved by the user
2026-12-13). Filed 2026-12-13 as a release fix into 1.0.0, by the user's ruling on the release's
documentation review (findings #4, #9, #17). It commits on `release/1.0.0` and reaches develop at `finish`
(`git-workflow` § Releases). Pre-review: none — no trigger: help strings and one rendered header.
**Type:** fix (user-facing text in shipped code)
**Priority:** P1 — release 1.0.0, a release fix (board-authoritative: read `queue`).
**Depends on:** none.
**Labels:** release-fix, cli, pi-package
**Points:** 3 (the orchestrator's estimate at filing, offered to the user with the ruling).
**Design reference:** `git-workflow` § Releases (a release fix is a CR; the documentation review).

## Context

The 1.0.0 documentation review read the user docs against the code. Three findings sit in shipped code:
- **#4:** `modelb-axi --help` says `--target-root` defaults to the real user home; without it (or
  `MODELB_TARGET_ROOT`) nothing is deployed (`deploy_skipped`), as the install guide already says.
- **#17:** the top-level description says the CLI is in "scaffold mode" when an install exists, but a run with no
  verb reports the install's freshness (`already_installed`); and `agents --help` names only the agent definitions,
  the policy and the lean-ctx config, though the verb also renders the stack skills, the `.gitignore` block, Pi
  trust and the bash-removing extension.
- **#9:** `pi-package/README.md`, the npm page of `@anthill-tec/modelb-pi`, starts at "Quick start" with no title
  and no word on what the package is.

## Scope

### §S1 — The help strings

- `--target-root`: "root for deployed assets (the `.agents/` skills, hooks and scripts stores; e.g. `~`); without
  it, or `MODELB_TARGET_ROOT`, nothing is deployed (outcome `deploy_skipped`)".
- The top-level description says that, with an install present and no command, the CLI reports the install's
  freshness (`already_installed`), and that project work uses a command.
- `agents --help` names everything the verb renders: the agent definitions, the stack skills, the permission policy,
  the bash-removing extension, the lean-ctx project config, the `.gitignore` block and Pi trust.

### §S2 — The package README's header

The generator that renders `pi-package/README.md` from the guide's marked regions writes a fixed header first: the
package name as the title and one line saying it is Model B's Pi package, providing worktree isolation for sub-agent
dispatch, with the install below. `pi-package/README.md` is re-rendered.

## Acceptance criteria

- **AC1:** each §S1 string appears in the real `--help` output, and the false claims ("default: the real user home",
  "scaffold mode") are gone. Asserted on the parser's help.
- **AC2:** the rendered package README opens with the §S2 header, then the guide's regions; `build.py --check` is
  clean. Asserted.

## Test scope

`test_installer`, `test_cli` (or the module that tests the parser's help), `test_agents_verb_permission_policy`,
`test_pi_package`, `test_install_guide`, the doc-gate modules `AGENTS.md` names, and `test_suite_hygiene`.

## Cycles

1. The help strings and the package README header (§S1, §S2; AC1, AC2).
2. VERIFY.
