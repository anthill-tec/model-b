# CR-MDB-140 — Test hygiene for release 1.1.0

**Status:** **VOID** 2026-12-19 (board `state: VOID`): overtaken by the test prune; no test-hygiene CR per release (DN-restructuring-plan, user ruling
2026-12-19). It was a seed, never a finished spec (filed 2026-12-13 by the user's ruling). Gap analysis and the
spec happen in order when this CR starts, after every other CR of release 1.1.0 has merged.
**Type:** test hygiene
**Priority:** P2 — release 1.1.0, wave 3: the release's test-hygiene CR, sequenced last, so the wave does not drain
and the release does not start while it is open (git-workflow § Releases).
**Depends on:** none (no dependency edge is added; the wave order keeps it last; board-authoritative: read `queue`).
**Labels:** tests, hygiene
**Points:** 5 (the user's estimate for the seed, 2026-12-13; the gap analysis re-measures it).
**Design reference:** git-workflow § Releases (the test-hygiene CR); AGENTS.md § Testing & QA (the suite is green and
hermetic; a failure is a regression); CR-MDB-052 (release 1.0.0's hygiene CR).

## Scope (seed)

The sweep git-workflow § Releases names, measured on develop once the release's other CRs have merged:

1. The suite's analyzer findings (`ruff check`, and the markdown lint of the shipped skills).
2. Its flaky, slow or network-bound tests.
3. Its skip reasons and duplicated helpers (`tests/_helpers.py`).
4. The hygiene notes release 1.1.0's CRs defer, added below as each CR closes.

## Deferred hygiene notes

- From CR-MDB-139 (2026-12-18): `tests.test_suite_hygiene`'s
  `AgentsMdTestingSectionS6Test.test_s6_every_module_count_in_agents_md_is_the_real_count` pins `AGENTS.md`'s stated
  module count, so every new test module needs an `AGENTS.md` edit. It is a text guard of the kind `gap-analysis`
  Rule 16 says to delete; weigh deleting it, or the count it pins.
