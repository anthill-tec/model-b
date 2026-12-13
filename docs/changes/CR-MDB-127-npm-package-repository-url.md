# CR-MDB-127 — Release fix: the Pi package names its repository, and release-check says when an npm package does not

**Status:** COMPLETED (plan 299, cycles 464–465; VERIFY 465 APPROVE, no findings; pre-merge gate on
`hotfix/1.0.1` 6032 tests, 17,078 results, 0 failed, 1 skip; approved by the user 2026-12-13). Filed 2026-12-13 as a release fix into hotfix 1.0.1, by the user's ruling after 1.0.0's npm
publish failed. It commits on `hotfix/1.0.1` and reaches master and develop at `finish` (`git-workflow` § Releases).
Pre-review: none — no trigger: one manifest field and one readiness item.
**Type:** fix (the shipped Pi package manifest and `release-check`)
**Priority:** P1 — hotfix 1.0.1, a release fix (board-authoritative: read `queue`).
**Depends on:** none.
**Labels:** release-fix, pi-package, release-check, npm
**Points:** 3 (the orchestrator's estimate, offered to the user with the ruling).
**Design reference:** `git-workflow` § Releases (a real failure at publish is fixed on a hotfix branch); npm provenance
(`npm publish --provenance` checks `package.json`'s `repository.url` against the repository that built it).

## Context

Release 1.0.0's publish run (49065572406) published to PyPI, but npm refused `@anthill-tec/modelb-pi@1.0.0` with
`E422`: "Failed to validate repository information: package.json: "repository.url" is "", expected to match
"https://github.com/anthill-tec/model-b" from provenance". `pi-package/package.json` has no `repository` field. The
rehearsal's dry-run publish does not verify provenance, and `release-check` does not read the field, so nothing
caught it. Any project with an `npm` release target and no matching repository URL fails the same way.

## Scope

### §S1 — The Pi package names its repository

`pi-package/package.json` gains `"repository": {"type": "git", "url": "https://github.com/anthill-tec/model-b"}`.

### §S2 — release-check reports an npm package without a matching repository URL

For each `npm:<dir>` release target, `release-check` reads `<dir>/package.json`'s `repository` (a string or an object's
`url`, with a `git+` prefix and a `.git` suffix ignored) and compares it with the origin's GitHub repository URL:
- matching: `ready`;
- missing or different: `missing`, naming the expected URL and the reason (npm provenance refuses the publish);
- an origin that is not a GitHub repository: `unknown`, naming what to check by hand.

## Acceptance criteria

- **AC1:** `pi-package/package.json`'s repository URL is `https://github.com/anthill-tec/model-b`. Asserted.
- **AC2:** `release-check` on a sandbox project with an `npm` target reports `ready` for a matching URL (string and
  object forms, with and without `git+` and `.git`), `missing` for an absent or different one, and `unknown` for a
  non-GitHub origin. Asserted.

## Test scope

`test_pi_package`, `test_release_check`, `test_install_guide`, the doc-gate modules `AGENTS.md` names, and
`test_suite_hygiene`.

## Cycles

1. The repository field and the release-check item (§S1, §S2; AC1, AC2).
2. VERIFY.
