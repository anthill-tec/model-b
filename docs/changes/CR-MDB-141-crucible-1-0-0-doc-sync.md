# CR-MDB-141 — Crucible 1.0.0 doc-sync: the skills follow the released client

**Status:** **VOID** 2026-12-19 (board `state: VOID`): prose only, its content is folded into the rewrite of the `crucible` skill (DN-restructuring-plan, user ruling
2026-12-19). It was a seed, never a finished spec (filed 2026-12-18 by the user's ruling, from Crucible's 1.0.0
send #1864). Gap analysis and the spec happen in order when this CR starts, against the installed Crucible 1.0.0
client's `--help`.
**Type:** doc-sync (skills, references, the declaration writer)
**Priority:** P1 — release 1.1.0, wave 3, after CR-MDB-139 (board-authoritative: read `queue`).
**Depends on:** none on the board; Crucible 1.0.0 installed on the machine (the user's step).
**Labels:** crucible, doc-sync
**Points:** 5 (the user's score, 2026-12-18).
**Design reference:** CR-MDB-108 (the Crucible 0.4.0 doc-sync); `skills-src/CRUCIBLE-HANDOVER.md`; Crucible #1864.

## Rationale

Crucible 1.0.0 (tag `1.0.0`, 2026-12-18) changes the client surface Model B's skills name. Until the skills follow it,
they keep workarounds the release removed and miss commands it added.

## Functionality expected

1. **Release records:** the release steps record a shipped release with its commit, ship date and packages. The
   board derives the release's CRs; `--crs` is described as an optional cross-check, and the interim "always pass
   `--crs`, never repair" rule is dropped (CR-CRU-314, 315, 316).
2. **Release steps:** `release-start` records the release when its branch is cut, and `release-gate` is the release
   branch's one gate before `finish` (CR-CRU-305, 310–313).
3. **Scope probing:** CR-MDB-119's scope probing uses the client's `scope` command, which answers what a scoped gate
   would select without running anything (CR-CRU-303).
4. **Retired workarounds:** the skills' "verbs without `--log`" exception goes (CR-CRU-298), and Model B's declaration
   writer reads the bun stream codec's default from the declaration schema instead of its own constant (CR-CRU-300).
5. **`queue-file`** is named nowhere in Model B's shipped text (CR-CRU-321).

## Acceptance criteria

- Every client command and flag the shipped skills name exists in the installed Crucible 1.0.0 clients' `--help`.
- A sandboxed `init` of a bun project declares the same stream codec as today, read from the installed schema.
- No shipped text names `queue-file` or the `--log` exception.

## Overrides

None: each item follows a change Crucible made to its own surface.
