# CR-MDB-139 — migrate writes only what a project lacks: no whole-suite bun entry beside declared tiers, no duplicate .gitignore lines

**Status:** PENDING — gap analysis 2026-12-18 (develop `179d7f9`); Pre-review: due — another project's surface
(Crucible's `crucible.targets` declaration).
**Type:** bug (migrate, init)
**Priority:** P1 — release 1.1.0, wave 3 (board-authoritative: read `queue`).
**Depends on:** none.
**Labels:** migrate, declaration, gitignore
**Points:** 3 (the user's score, 2026-12-13).
**Design reference:** DN-multi-harness-deploy-model §D29 (test tools declared per modality); CR-MDB-099, CR-MDB-082,
CR-MDB-094; Crucible #1861.

## Rationale

Crucible's `package.json` declares its bun tiers as their own suites (`test:unit`, `test:integration`). `modelb-axi
migrate` 1.0.1 declared its plain `test` script beside them and marked it the whole-suite run. The bun client's
gate runs the marked entry as its regression, then each declared suite it does not run on its own, so every bun
test ran twice: 16,865 tests became 22,238, about 4 minutes longer, and the board counted each test twice. With the
entry removed, the gate went back to 16,865. The same run appended Model B's `.gitignore` block although every line
in it was already in the file.

## Functionality expected

1. **No whole-suite bun entry beside tier suites.** When a project's bun tier suites (`test:<tier>` scripts) are
   declared, whether they already were or the same `init` or `migrate` run declares them, the run neither declares
   the plain `test` script as a whole-suite entry nor marks any entry the whole-suite run. A project with no tier
   suites keeps today's behaviour, and an entry the project itself declared or marked is left as it is.
2. **The `.gitignore` block holds only what the file lacks.** Model B's managed block carries only the lines the
   rest of the file does not already hold. A file holding every line gets no block, unless it records an opt-out,
   which the block keeps. An existing block sheds the lines the file holds elsewhere. The project's own lines are
   never altered.

## Acceptance criteria

- A sandboxed `migrate` of a project shaped like Crucible's (`test`, `test:unit` and `test:integration` scripts, the
  two tiers declared) leaves `package.json` unchanged, and a second run writes nothing.
- A sandboxed `init` and `migrate` of a project whose scripts are `test`, `test:unit` and `test:integration`, none
  declared, declares the two tiers and no whole-suite entry; a project with only a `test` script still gets it
  declared and marked, as today.
- `migrate` of a project whose `.gitignore` already holds every line of the block leaves the file byte for byte; one
  holding some of them gains a block with only the others; a block that repeats lines the file holds elsewhere is
  reduced to the rest; a recorded opt-out survives each case.

## Gap analysis (2026-12-18)

- **Drift:** none in the code since the seed (no commit to `modelb_axi/`, `tests/` or `generator/` after `e07ccf9`).
  The premise holds: `declaration._plan_package` declares each undeclared `test`/`test:*` script and `_mark` marks
  `test` when nothing is marked; `scaffold._with_gitignore_block` appends the whole block when the file has none.
- **The bun client** (Crucible 1.0.0 `bun-crucible.py --help`): `regression` runs the marked entry when one is
  marked, else the full-suite `bun test`; the pre-merge gate adds each declared suite it does not run as a run of
  its own. Crucible's measurement with the entry removed (16,865 tests) settles that no marked entry means no
  doubled run for its project.
- **Baseline:** `test_declaration_detection`, `_verbs`, `_writers`, `_schema`, `test_scaffold`, `test_migrate`
  through the client, 2026-12-18T18:43Z: 625 tests, 1,005 results, 0 failed, 0 skipped (the schema checks against the
  installed Crucible 1.0.0).
- **Orchestrator's in-scope readings (reported to the user):** "declared tiers" includes tiers the same run declares,
  since `init` starts with none; the opt-out marker stays in the block whatever lines are present, since `migrate`
  reads it back from there.
- **Outside this CR:** what `migrate` deletes (CR-MDB-142 item 7).

## Overrides (consented by the user, 2026-12-18)

| Override | Earlier rule | Rationale |
|---|---|---|
| The managed `.gitignore` block adds only the lines the file lacks | CR-MDB-094 §S1: a file without the block gets the whole block appended | Crucible #1861: the appended block repeated every line the file already held |
| `migrate` and `init` neither add nor mark a whole-suite bun entry when the project declares its own tier suites | CR-MDB-099 (DN §D29) and CR-MDB-082: with no entry marked, `test` is declared and marked, with coverage | Crucible #1861: the gate ran every bun test twice (16,865 to 22,238 tests, about 4 minutes longer) and the board counted each twice |
