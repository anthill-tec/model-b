# CR-MDB-107 — The knowledge category is listed whole; the export fallback retires

**Status:** PENDING. Filed 2026-11-14 as a seed, by the user's ruling answering Crucible #1617. Specified
2026-12-11 from the gap analysis and the user's rulings R1 and R2, recorded in PRD D5.
Pre-review: due — the CR changes `contracts/lean-ctx.md`, and its gap analysis needed the user's rulings.

**Type:** fix (the knowledge-load rules)
**Priority:** P2 — release 1.0.0, wave 2 (the board is authoritative: read `queue`).
**Points:** 3. Re-measured at gap analysis, up from the seed's 2: the scaffolded `AGENTS.md` section and
PRD D5 also state the fallback.
**Depends on:** lean-ctx 3.12.5 or later on the machine (the paged listing, lean-ctx#2248). 3.12.17 is installed.
**Labels:** knowledge-store, lean-ctx, bootstrap, scaffold

**Design reference:**

- PRD-model-b-rationalization D5: the category is kept within one listing (2026-10-29), amended 2026-12-11.
- `orchestration-common` § Memory; the `bootstrap` skill's Step 0.6.
- `contracts/lean-ctx.md` § Knowledge store and its request (g).
- lean-ctx#2248, fixed in lean-ctx 3.12.5 (2026-11-14).
- CR-MDB-088: execution knowledge always in the store.

## Context

The rules keep a category within what one listing shows. A listing showed at most lean-ctx's global
`recall_facts_limit` (10). When it showed fewer facts than the category held, the rest was to be read "from
the store's complete export", without saying how. Crucible hit it on 2026-11-14 (#1617: `showing 10/41`) and
read the export with a script of its own. Model B filed request (g) upstream.

The gap analysis measured:

- **lean-ctx answered (g) in 3.12.5.** A category listing takes `limit` (1–200) and `offset`. Its header names
  the window (`showing 11-20/41`) and, while facts remain, the next offset. Every fact a window returns counts
  as recalled, so a whole listing protects every fact from decay. Measured through Pi's bridge on 3.12.17:
  `limit=200` answers `showing 10/10`; `limit=1`, `offset=9` answers `showing 10-10/10`.
- **The export is hard to read correctly.** It holds every revision, and removed facts keep their closed
  rows: Model B's export had 133 rows for 23 live facts, and 61 keys with no live row at all. De-duplicating
  by key, as Crucible did, brings removed facts back. The live set is the rows with an empty `valid_until`.
- **A rewrite can keep the old value.** `remember` under an existing key compares the two texts' word sets.
  When they share more than 80% of their words, it confirms the fact instead of superseding it, and keeps the
  old text unless the new one is longer (`ProjectKnowledge::remember`, `rust/src/core/knowledge/core.rs`, the
  same in 3.11.4). Its answer then says `Confirmed`, not `Updated`. Measured at the 2026-12-11 bootstrap: a
  rewrite that changed one paragraph of a 3.3 KB fact, at the same length, left the fact unchanged.
- The fallback is stated in five places: `orchestration-common` § Memory, `bootstrap` Step 0.6, the lean-ctx
  section `init` renders into a project's `AGENTS.md` (`_render_lean_ctx_section`), `contracts/lean-ctx.md`
  and PRD D5. The shutdown skill names no export.

**The user's rulings (2026-12-11):**

- **R1:** retire the export fallback. The category is listed whole, page by page.
- **R2:** keep the 10-fact bound. A larger category is listed whole and reconciled down to 10.

## Scope

### §S1 — The rules: list whole, keep to 10 (`orchestration-common`, `bootstrap`)

1. **§ Memory's "One listing holds the category" becomes "The category is listed whole, and kept to 10
   facts".** Every load lists the whole category, page by page, before the run's first remember- or
   remove-class write. A category holding more than 10 facts is reported and reconciled down to 10 by
   Mainline or Solo; a Track reports it. The PRD citation becomes D5 (2026-10-29, amended 2026-12-11).
2. **A listing that still shows fewer facts than the category holds** — the store's listing cannot page —
   is reported with the remediation: update lean-ctx (3.12.5 or later). Nothing is read from an export.
3. **The restored facts are those the listing shows below 30% confidence** (drops "(or the export)").
4. **`bootstrap` Step 0.6:** item 2 lists the whole category, page by page; item 3 reports a category over
   10 facts, and a listing that cannot page with its remediation; item 4 drops "(or the export)".
5. The skills keep capability words (DN §D18): "the store's listing", "page by page". The tool forms are in
   the contract and the scaffolded section.

### §S2 — The scaffolded `AGENTS.md` section (`_render_lean_ctx_section`)

1. **The List bullet:** list the category with `action=recall`, `category=<category>` and `limit=200`. While
   the header names a next offset, list again with that `offset`. The category is kept to 10 facts. When the
   header still shows fewer facts than its total, lean-ctx is older than 3.12.5: run `lean-ctx update`. A
   Track only lists. The export sentences go.
2. **The Rewrite-first bullet** drops "(or the export)".

### §S3 — The contract and the PRD

1. **`contracts/lean-ctx.md` § Knowledge verbs:** four verbs. The list form is `recall` + `category` +
   `limit`, paged with `offset`; export is dropped.
2. **§ Pitfalls:**
   - "The listing limit" is rewritten: a listing shows `limit` facts (default
     `memory.knowledge.recall_facts_limit`, 10, now settable in a project's `.lean-ctx.toml`), from 3.12.5;
     the header names the window and the next offset; every listed fact counts as recalled.
   - "Export" is removed.
   - "The archive is bounded and shared" ends "the 10-fact bound is the prevention".
3. **Request (g):** **Closed.** lean-ctx 3.12.5's answer: `limit` and `offset` on a category listing, and a
   project-level `recall_facts_limit` (lean-ctx#2248). Its `Status: to file.` goes.
4. **PRD D5:** an amendment dated 2026-12-11 records R1 and R2 and the measurement.

### §S4 — A rewrite that keeps the old value (proposed by the gap analysis; the user decides)

1. **The contract** gains a pitfall: "A rewrite can keep the old value", with the rule measured above and its
   source.
2. **§ Memory** gains one sentence: a rewrite that changes a fact must answer that it updated it. One that
   answers that it confirmed the fact kept the old text, so the fact is removed and remembered again.
3. **The scaffolded Rewrite-first bullet** says the same with the tool's words: `Updated` and `Confirmed`,
   `action=remove`, then `action=remember`.

## Non-goals

- Reading the export. No surface states how to read it after this CR.
- A minimum lean-ctx version check in the installer or `init`: the requirements row has no version probe.
- Changing the 10-fact bound, the restore rules or the decay rules.
- The scaffolded `.lean-ctx.toml`: the listing passes `limit` itself, so no project key is added.

## Acceptance criteria

- **AC1:** `orchestration-common` § Memory and `bootstrap` Step 0.6 state §S1: the whole category listed page
  by page, the 10-fact bound, the report and remediation for a listing that cannot page, and restored facts
  read from the listing only. Neither names the export. (Reviewed, not tested: prose.)
- **AC2:** `init` renders the lean-ctx section with §S2's List bullet: `limit=200`, the next `offset`, the
  10-fact bound and `lean-ctx update`. It names no `action=export`, and the Rewrite-first bullet names no
  export. Tested from `init`'s output.
- **AC3:** `contracts/lean-ctx.md` lists four knowledge verbs, states the paged listing and its 3.12.5
  floor, has no Export pitfall, and records (g) closed with lean-ctx#2248. PRD D5 carries the 2026-12-11
  amendment. (Reviewed.)
- **AC4:** the tests that pinned the retired fallback's words are removed or moved to the new behaviour, each
  with a `# MIGRATED at CR-MDB-107` note. No test pins prose beyond what `init` renders.
- **AC5 (§S4, if approved):** the contract's new pitfall, § Memory's sentence, and the scaffolded Rewrite-first
  bullet naming `Updated`, `Confirmed`, `action=remove` and `action=remember`. Tested from `init`'s output.

## Cycles

1. **The scaffolded section (§S2, §S4.3)** — red-green.
2. **The rules, contract and PRD (§S1, §S3, §S4.1–2), and the guards** — red-green.
3. **VERIFY.**
