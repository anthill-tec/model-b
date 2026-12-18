# CR-MDB-139 — migrate writes only what a project lacks: no whole-suite bun entry beside declared tiers, no duplicate .gitignore lines

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-13 by the user's ruling, from Crucible's
report #1861 on `modelb-axi migrate` 1.0.1). Gap analysis and the spec happen in order when this CR starts.
**Type:** bug (migrate, init)
**Priority:** P1 — release 1.1.0, wave 3, first in the wave (board-authoritative: read `queue`).
**Depends on:** none.
**Labels:** migrate, declaration, gitignore
**Points:** 3 (the user's score, 2026-12-13).
**Design reference:** DN-multi-harness-deploy-model §D29 (test tools declared per modality); CR-MDB-099, CR-MDB-082,
CR-MDB-094.

## The report (Crucible #1861, 2026-12-13)

Crucible's `package.json` declares its bun tiers as their own suites, `test:unit` and `test:integration`, each a
script that runs one tier. `modelb-axi migrate` 1.0.1 added a whole-suite target beside them:

```json
"test": { "framework": "bun-test", "junit": "flag", "coverage": "lcov", "test": true }
```

The bun client's gate always runs the entry marked `"test": true` as the whole suite, then the declared suites. So
every bun test ran twice: the gate went from 16,865 to 22,238 tests, about 4 minutes longer, and every bun test was
counted twice on the board. Crucible removed the entry (develop `eaa1e3fa`); the next `migrate` would add it back.

The same run appended Model B's `.gitignore` block although every line in it was already in the file.

## Confirmed against the code (develop `30bf790`)

- `declaration._plan_package` declares every `test` and `test:*` script that `crucible.targets` does not already
  hold; Crucible's `test` script was not declared, so `migrate` added it.
- `declaration._mark` marks `test` as the whole-suite entry (with `coverage: "lcov"`) whenever no entry is marked,
  whatever tiers the project already declares.
- `scaffold.apply_gitignore_block` / `_with_gitignore_block` write the managed block whole, whether or not its lines
  are already in the file.

## Scope (seed)

1. When a project's `crucible.targets` already declares tier suites (bun `test:*` entries), `migrate` and `init`
   neither add a whole-suite entry for the plain `test` script nor mark one; a project with no declared tiers keeps
   today's behaviour. The gap analysis settles the exact rule against the bun client's `--help` and the installed
   declaration schema (how the gate treats declared suites with no marked entry).
2. The managed `.gitignore` block carries only the lines the file does not already have; a file holding every line
   is left as it is.
3. Tests for both, through a sandboxed `migrate` of a project shaped like Crucible's `package.json`.

## Overrides (consented by the user, 2026-12-18)

| Override | Earlier rule | Rationale |
|---|---|---|
| The managed `.gitignore` block adds only the lines the file lacks | CR-MDB-094 §S1: a file without the block gets the whole block appended | Crucible #1861: the appended block repeated every line the file already held |
| `migrate` and `init` neither add nor mark a whole-suite bun entry when the project declares its own tier suites | CR-MDB-099 (DN §D29) and CR-MDB-082: with no entry marked, `test` is declared and marked, with coverage | Crucible #1861: the gate ran every bun test twice (16,865 to 22,238 tests, about 4 minutes longer) and the board counted each twice |
