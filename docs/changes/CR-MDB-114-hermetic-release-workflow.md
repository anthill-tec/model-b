# CR-MDB-114 — The rendered release workflow runs each test tier hermetically, through Crucible 0.5.0's CLI

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-11-27 by the user's ruling, on Crucible's
request #1702, which #1621 promised). Held for Crucible 0.5.0, which the user expects to be installed before release
1.0.0 (2026-11-27): nothing is designed or built until its release notes and changelog are in hand and the
user has upgraded the local install. Gap analysis and the spec happen in
order when this CR starts. Pre-review: due (it changes the rendered workflow other projects run, and the
user's ruling was needed).
**Type:** feature (`workflows-src/`, the rendered release workflow)
**Priority:** P2 — release 1.0.0, wave 2, before CR-MDB-052 (user 2026-11-27: in 1.0.0; wave 3 belongs to
1.1.0; board-authoritative: read `queue`).
**Depends on:** off the board, Crucible 0.5.0 released and installed (CR-CRU-270, the hermetic CLI).
**Labels:** workflows, release, ci, crucible, testing
**Design reference:** PRD-model-b-rationalization D6 (2026-11-21: requests read in time order); Crucible's
requests #1619 (item D), #1621 and #1702; CR-CRU-270
(`docs/changes/CR-CRU-270-a-run-can-be-hermetic-behind-a-tripwire.md` in Crucible); CR-MDB-067 and
CR-MDB-070 (the release workflow and its test job).

## Context

Crucible 0.5.0 ships a standalone hermetic CLI (`_crucible_hermetic.py`, with `_crucible_tripwire.py`,
stdlib only, a fleet file in the `crucible-axi` wheel). It runs a command in a new unprivileged user and
network namespace with only `lo`, every capability dropped, an empty `HOME`, the `XDG_*` and operator
registry variables unset and `DOCKER_HOST` pointed nowhere, while keeping the toolchain stores. A tripwire on
each `--port` answers 503 and logs a `HIT` line; exit 99 means a test reached an operator endpoint, 90–95 a
setup failure. Crucible's own CI runs every tier step through it, board-free. Crucible asks (its request of
2026-11-27) that the release workflow Model B renders for adopting projects do the same, so a leaking test
fails the job.

## Scope (seed)

1. **Each rendered test-tier step runs through the hermetic CLI** (`workflows-src/release/test-*.yml`, per
   stack), naming at least the shipped board port `3849` as a tripwire.
2. **The setup it needs:** a Linux runner (`unshare`, `setpriv`, `ip`); on ubuntu-24.04 the AppArmor sysctl
   step (`kernel.apparmor_restrict_unprivileged_userns=0`) before the first hermetic step; every step that
   needs the network (dependency, browser and test-cache installs) before the hermetic steps.
3. **How the workflow reaches the CLI:** through the installed fleet or the `crucible-axi` wheel, decided at
   gap analysis.
4. **Optionally a deliberate-trip probe step** proving the tripwire fires (exit 99 and a `HIT … port=3849`
   line), decided at gap analysis.
5. **The guards move with the rendered workflow** (`tests/test_init_release_workflow.py` and the workflow
   tests), and Model B's own `.github/workflows/release.yml` is rendered again.

## User rulings to take at gap analysis

- **The client's `--hermetic` switch** (0.5.0, every client's tier verbs, `test` and `pre-merge-gate`, for
  local and agent runs): whether agent briefs or the pre-merge gate's guidance use it (user, 2026-11-27:
  decided at this CR's gap analysis; not part of Crucible's request).

## Non-goals

- **The unit-tier dependency verdict** (`scripts/hermetic/unit-check.sh`, its hooks and `unit-verdict.py`)
  stays in Crucible's repository and is not shipped in 0.5.0.
- **macOS and Windows runners** (refused explicitly by the CLI).

## To measure at gap analysis

- 0.5.0's release notes against this seed (the CLI's flags, exit codes and install layout, `[hermetic]`).
- Each stack's test job in `workflows-src/release/` and which of its steps need the network.
- The score (5 points filed) and the behaviour units.
