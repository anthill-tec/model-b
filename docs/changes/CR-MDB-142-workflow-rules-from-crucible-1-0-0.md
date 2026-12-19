# CR-MDB-142 — Workflow rules from Crucible 1.0.0: scoped CR gates, spec quality, continuity, DRY, and the board alone holds workflow state

**Status:** **VOID** 2026-12-19 (board `state: VOID`): overtaken by `docs/architecture.md` and the skill rewrites (DN-restructuring-plan, user ruling
2026-12-19). It was a seed, never a finished spec (filed 2026-12-18 by the user's ruling, from Crucible's 1.0.0
send #1864; the user consented to each override below on 2026-12-18). Gap analysis and the spec happen in order when
this CR starts.
**Type:** workflow rules (skills, references, AGENTS.md, `migrate`)
**Priority:** P1 — release 1.1.0, wave 3, after CR-MDB-141 (board-authoritative: read `queue`).
**Depends on:** none on the board; Crucible 1.0.0 installed (the scoped gate needs its `cr-close`).
**Labels:** workflow, skills, migrate
**Points:** 8 (the user's score, 2026-12-18).
**Design reference:** Crucible #1864 §3–§4; CR-MDB-115, CR-MDB-096, CR-MDB-048; DN-model-b-language (locked).

## Rationale

Crucible's user ruled these for Crucible's own runs (2026-12-15 to 2026-12-17) and sent them for Model B's workflow.
They address the problems the runs showed: full gates on every CR, specs so detailed that gap analyses spent more than
the code, CRs that changed earlier CRs' behaviour without saying so, rules copied into several places, and a second
copy of the queue in `docs/changes/README.md`.

## Functionality expected

1. **Scoped CR gates.** A CR's pre-merge gate is scoped to the suites its change selects; the last CR of each wave
   gates in full; the release and CI run the full gates.
2. **Spec quality: no over-specifying.** A spec states, in unambiguous terms, the functionality expected and
   acceptance criteria that can be checked; it leaves the implementation open (field names, wire shapes, wording,
   module placement, ordering). A gap analysis captures what changed in the code base since the CR was planned and
   updates the spec only where the functionality drifted, in a short drift-and-rulings note, never a contract
   section. The detail that keeps a cycle from stopping (fields, refusals, UI text, ordering, how a test reads it) is
   the orchestrator's in-scope choice and goes into the RED brief. This replaces, in one place (item 5), the rule
   that an AC names exact fields, values and signatures, today in `cr-authoring` § "ACs are precise testing gates"
   and repeated in `orchestration-common` § "Commit + doc conventions", and moves `gap-analysis`'s field-name
   checklist to the RED brief. Crucible's withdrawn "contracts dimension" is not adopted.
3. **Pre-review trigger.** The spec pre-review is no longer triggered because the gap analysis needed a user ruling;
   it stays for CRs of 8 points or more and for cross-project surfaces.
4. **Continuity and explicit overrides.** A spec states its rationale. A new CR names the earlier CRs (and PRD or DN
   rulings) that define the behaviour it touches, and any change to that behaviour is presented to the user as
   "Override / Rationale" and goes ahead only with the user's consent: at filing, at the gap analysis and at any
   amendment. The gap analysis never changes a criterion's intent on its own.
5. **DRY.** Each rule lives in one place; a missed rule is followed, never copied; the knowledge store holds only the
   user's rulings and the state of the work, and a fact restating a workflow rule is removed at reconciliation; briefs
   cite rules rather than restate them.
6. **In-scope choices.** Choices inside the approved scope (a field name, an agent's defect in its own new test, an
   interpretation the spec supports) are the orchestrator's, made and reported; only scope, design, priority and merge
   sign-off go to the user.
7. **The board alone holds workflow state.** Model B's `docs/changes/README.md` is deleted with every rule and gate
   that refers to it; `init` creates no CR index; `migrate` deletes such a file from an older project and reports it.

8. **Every surface that carries a rule changes with it, in one place each.** The rules reach the orchestrator's
   own active skills (`skills-src/`, which Model B's sessions load), the generated agent definitions
   (`generator/templates/`, regenerated), what `init` and `migrate` render into a project, and Model B's own
   `AGENTS.md`. Found on develop `bf789d3`:
   - the exact-fields rule: `skills-src/cr-authoring/SKILL.md` § "ACs are precise testing gates",
     `skills-src/model-b/references/orchestration-common.md` § "Commit + doc conventions", and
     `generator/templates/verify.md.tmpl` (VERIFY checks "exact field names / enum values / signatures" against the
     spec; under item 2 it checks the spec's criteria, and the contract the RED brief fixed), and
     `generator/templates/red.md.tmpl` (RED asserts "the spec's own names, signatures, values and error types" and
     "the EXACT spec requirements"; its "The spec outranks the brief" becomes: the spec fixes the functionality and
     criteria, and the brief fixes the contract detail);
   - Rule 21's ruling trigger: `skills-src/gap-analysis/SKILL.md`, `skills-src/model-b/SKILL.md`,
     `skills-src/crucible/SKILL.md`, `orchestration-common.md` and `generator/templates/verify.md.tmpl`;
   - "payload/API shape choices" and "lock the spec": `skills-src/model-b/references/orchestration-mainline.md`;
   - the read-only README: Model B's `AGENTS.md` and the tests that pin it (`tests/test_board_holds_the_queue.py`
     and the others the gap analysis finds).
   The user's ruling (2026-12-18): these rules bind the orchestrator from now on, before this CR merges.

## Acceptance criteria

- The close-out reference runs a scoped gate for a CR and a full gate for a wave's last CR, and `cr-close` accepts it.
- `cr-authoring` and `gap-analysis` carry items 2–4; `orchestration-common` carries 5; `orchestration-mainline`
  carries 6.
- No shipped text or test refers to `docs/changes/README.md` as a queue or index, and a sandboxed `migrate` of a
  project holding one deletes it.
- The exact-fields rule and Rule 21's ruling trigger appear nowhere in `skills-src/` or `generator/templates/`, and
  the regenerated VERIFY definitions check against the spec's criteria and the RED brief's contract.
- Each rule of items 2–6 is stated in one place; every other surface points to it.

## Overrides (consented by the user, 2026-12-18)

| Override | Earlier rule | Rationale |
|---|---|---|
| A CR's gate is scoped; a wave's last CR gates in full | CR-MDB-115 (narrowed to no scoped per-CR gate) | That narrowing came from Crucible's wrong 0.5.0 note; Crucible 1.0.0's `cr-close` accepts a scoped gate (CR-CRU-317). |
| A spec states functionality and checkable criteria, not implementation detail; contract detail goes into the RED brief | `cr-authoring` § "ACs are precise testing gates" (exact fields, values, signatures); `orchestration-common` § "Commit + doc conventions" (the same rule); `gap-analysis`'s field-name checklist | Detailed specs broke as the code moved, and analyses cost more than the code (Crucible #1864 §3, its user's ruling 2026-12-16). |
| Rule 21's "needed a user ruling" trigger is dropped | CR-MDB-096 | It fired on nearly every CR. |
| `docs/changes/README.md` is deleted, and `migrate` deletes older projects' copies | CR-MDB-048 (kept as read-only history) | The board holds workflow state; a second copy drifts. |
| "Payload/API shape choices" at a wave start narrowed to those that change scope or design | `orchestration-mainline` § Deferred-items register | The wording read as if every field name needed the user. |
