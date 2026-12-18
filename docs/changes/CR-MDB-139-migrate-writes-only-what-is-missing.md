# CR-MDB-139 — migrate writes only what a project lacks: no whole-suite bun entry beside declared tiers, no duplicate .gitignore lines

**Status:** COMPLETED (plan 300: RED→GREEN 466, VERIFY 467 PASS with N1–N3 fixed in FIX 468 by the user's choice; the
skill-bundle guards' Crucible 1.0.0 update folded into FIX 468 by the user's ruling; pre-merge gate 6093 tests, 17,162
results, 0 failed, 1 pending; empty `HOME` 6083 tests, 18 skips, the home left empty; clean runner 6017 tests, 0
failed, 34 skips; coverage 10091/10847, 93.0%; merge approved by the user 2026-12-18). Gap analysis 2026-12-18
(develop `179d7f9`); Pre-review: ran — another project's surface (Crucible's `crucible.targets` declaration);
FOLD-FIRST, P1–P9 folded 2026-12-18 (P5 and P9 by the user's ruling).
**Type:** bug (migrate, init)
**Priority:** P1 — release 1.1.0, wave 3 (board-authoritative: read `queue`).
**Depends on:** none.
**Labels:** migrate, declaration, gitignore
**Points:** 5 (re-scored at the gap analysis, the user's approval 2026-12-18; 3 when filed).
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

The rules hold for every command that writes these files: `init`, `migrate` and `agents`.

1. **No whole-suite bun entry beside bun-test tier suites.** When a project declares bun tier suites that run under
   `bun-test` (`test:<tier>` scripts), whether already declared or declared by the same run, no whole-suite entry is
   added and no entry is marked the whole-suite run: not the plain `test` script, not the script an older
   `crucible.testScript` names, and not a `test` entry the project declared without marking. An entry the project
   itself marked is left as it is. A project with no bun-test tiers keeps today's behaviour, including one whose
   tiers all run under another framework (Playwright, Vitest), so its bun tests still run in the gate.
2. **Flags the gate will not pass are named.** When the run leaves the `test` script unmarked beside bun-test tiers
   and that script passes flags to `bun test`, the run reports a follow-up naming them: the gate's whole-suite
   fallback runs a bare `bun test`.
3. **The `.gitignore` block holds only what the file lacks.** Model B's managed block carries only the lines the rest
   of the file does not already hold. A line counts as held only when the same pattern stands outside the block,
   ignoring its line ending and trailing spaces, with no later negation (`!`) of it; a different pattern (`.env` and
   `/.env`, `.pi` and `/.pi`) does not count. A file holding every line gets no block, unless it records an opt-out,
   which the block keeps; an existing block sheds the lines the file holds elsewhere, and is removed when nothing is
   left in it and it records no opt-out. An opt-out that the project's own lines undo is reported as a warning. The
   project's own lines are never altered.

## Acceptance criteria

- A sandboxed `migrate` and `agents` of a project shaped like Crucible's (`test`, `test:unit` and `test:integration`
  scripts, the two tiers declared under `bun-test`) leave `package.json` unchanged, and a second run writes nothing.
- A sandboxed `init` and `migrate` of a project whose scripts are `test`, `test:unit` and `test:integration`, none
  declared, declare the two tiers and no whole-suite entry.
- With bun-test tiers declared, none of these is marked: an unmarked `test` entry the project declared, and the
  script an older `crucible.testScript` names; a `test` entry the project marked stays marked.
- A project with only a `test` script, and one whose tiers all run under Playwright, still get `test` declared and
  marked, as today.
- A `test` script of `bun test --preload ./setup.ts` beside bun-test tiers yields a follow-up naming `--preload
  ./setup.ts`.
- `init`, `migrate` and `agents` over a `.gitignore` already holding every block line, in LF and in CRLF, leave its
  lines as they were, with no block (`init` adds only its own missing lines).
- A `.gitignore` holding some of the lines gains a block with only the others; `/.env` in the file does not count
  as `.env`, and a line negated later in the file is still added.
- A block that repeats lines the file holds elsewhere is reduced to the rest, and removed when nothing is left; a
  recorded opt-out survives each case, and an opt-out the project's lines undo is warned about.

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
- **DN §D29** carries the amendment this CR's second override makes (2026-12-18).

## Overrides (consented by the user, 2026-12-18)

| Override | Earlier rule | Rationale |
|---|---|---|
| The managed `.gitignore` block adds only the lines the file lacks | CR-MDB-094 §S1: a file without the block gets the whole block appended | Crucible #1861: the appended block repeated every line the file already held |
| `migrate` and `init` neither add nor mark a whole-suite bun entry when the project declares its own tier suites | CR-MDB-099 (DN §D29) and CR-MDB-082: with no entry marked, `test` is declared and marked, with coverage | Crucible #1861: the gate ran every bun test twice (16,865 to 22,238 tests, about 4 minutes longer) and the board counted each twice |
