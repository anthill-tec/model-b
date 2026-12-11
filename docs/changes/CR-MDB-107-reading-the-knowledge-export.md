# CR-MDB-107 — The knowledge category is listed whole; the export fallback retires

**Status:** COMPLETED (plan 288, cycles 421–424; cycle 422 had no RED, by the spec; VERIFY 423 approved with S1, N1
and N2, all fixed by the user's ruling in FIX cycle 424; editable-install run and pre-merge gate 5671 tests, 14,704
results, 0 failed, 1 pending; empty `HOME` 5661 tests, 18 skips, the home left empty; clean runner 5597 tests, 0 failed,
33 skips; coverage 9152/9838, 93.0%, no drop; merge approved by the user 2026-12-11). Filed 2026-11-14 as a seed, by the user's ruling answering Crucible #1617. Specified
2026-12-11 from the gap analysis and the user's rulings R1–R3, recorded in PRD D5.
Pre-review: ran (CR-MDB-107-SPEC-REVIEW, FOLD-FIRST, P1–P10, all folded 2026-12-11). The CR changes
`contracts/lean-ctx.md`, and its gap analysis needed the user's rulings.

**Type:** fix (the knowledge-load rules)

**Priority:** P2 — release 1.0.0, wave 2 (the board is authoritative: read `queue`).

**Points:** 5. Re-measured: the seed's 2 became 3 at gap analysis (the scaffolded section and PRD D5 also state
the fallback), and 5 with R3 (§S4), as the pre-review scored it.

**Depends on:** lean-ctx 3.12.5 or later on the machine (the paged listing, lean-ctx#2248). 3.12.17 is installed.

**Labels:** knowledge-store, lean-ctx, bootstrap, scaffold

**Design reference:**

- PRD-model-b-rationalization D5: the category is kept within one listing (2026-10-29), amended 2026-12-11.
- `orchestration-common` § Memory; the `bootstrap` skill's Step 0.6.
- `contracts/lean-ctx.md` § Knowledge store and its request (g).
- lean-ctx#2248, fixed in lean-ctx 3.12.5 (2026-11-14).
- CR-MDB-088: execution knowledge always in the store. CR-MDB-055: refreshing scaffolded prose.

## Context

The rules keep a category within what one listing shows. A listing showed at most lean-ctx's global
`recall_facts_limit` (10). When it showed fewer facts than the category held, the rest was to be read "from
the store's complete export", without saying how. Crucible hit it on 2026-11-14 (#1617: `showing 10/41`) and
read the export with a script of its own. Model B filed request (g) upstream.

The gap analysis and the pre-review measured, on lean-ctx 3.12.17:

- **lean-ctx answered (g) in 3.12.5.** A category listing takes `limit` (1–200) and `offset`. The answer's header
  reads `showing <n>/<total>` (`<from>-<to>` past offset 0). While facts remain, the answer has a line
  `→ more: recall category=<c> offset=<next> (<k> remaining)` (`format_facts_window`,
  `rust/crates/lean-ctx-server/src/tools/ctx_knowledge/search.rs`). Every fact a window returns counts as recalled,
  so a whole listing protects every fact from decay, whatever the category's size. Through Pi's bridge: `limit=200`
  answers `showing 10/10`; `limit=1`, `offset=9` answers `showing 10-10/10`.
- **A listing can show fewer facts than its total on a current lean-ctx:** the context gateway withholds some facts
  from the answer, with no `→ more` line.
- **The export is hard to read correctly.** It holds every revision, and removed facts keep their closed rows:
  Model B's export had 133 rows for 23 live facts, and 61 keys with no live row. De-duplicating by key, as Crucible
  did, brings removed facts back. The live set is the rows with an empty `valid_until`.
- **A rewrite can keep the old text.** `remember` under a key with a live fact compares the two texts' word sets
  (`string_similarity`, `rust/src/core/knowledge/ranking.rs`). Above 80% overlap it confirms the fact instead of
  superseding it, and keeps the old text unless the new one is longer (`ProjectKnowledge::remember`,
  `rust/src/core/knowledge/core.rs`; the same in 3.11.4). The answer is `Confirmed […]` either way; a superseding
  write answers `Updated […]`. One changed word in a ten-word fact is already 82% overlap. Measured at the
  2026-12-11 bootstrap: a rewrite of one paragraph of a 3.3 KB fact, at the same length, left the fact unchanged.
- **A `remember` under a key with no live fact passes admission:** it can answer `Skipped […]` and store nothing, or
  `Merged [<c>] <k> into existing [<c>/<other key>]` and fold the text into another key's fact. A new fact answers
  `Remembered […]`.
- The fallback and the one-listing bound are stated in `orchestration-common` § Memory (three bullets), `bootstrap`
  Step 0.6, the lean-ctx section `init` renders (`_render_lean_ctx_section`, for the root and each monorepo
  sub-project), `contracts/lean-ctx.md` (the verbs, three pitfalls, the levers' last sentence, (g) and the status
  line) and PRD D5. The shutdown skill names neither.

**The user's rulings (2026-12-11):**

- **R1:** retire the export fallback. The category is listed whole, page by page.
- **R2:** keep the 10-fact bound, so the facts stay few and sharp: every load stays cheap, reconciliation is forced,
  and the store's fact cap is shared with lean-ctx's automatic captures.
- **R3:** fix the silent rewrite in this CR (§S4).

## Scope

### §S1 — The rules: list whole, keep to 10 (`orchestration-common`, `bootstrap`)

1. **§ Memory's "One listing holds the category" becomes "The category is listed whole, and kept to 10
   facts"** (PRD D5, 2026-10-29, amended 2026-12-11). Every load lists the whole category, page by page, before
   the run's first remember- or remove-class write. A category holding more than 10 facts is reported and
   reconciled down to 10 by Mainline or Solo; a Track reports it.
2. **A listing that shows fewer facts than its total and names no next page:**
   - on lean-ctx older than 3.12.5 (the listing cannot page), it is reported to the user with the remediation:
     update lean-ctx to 3.12.5 or later (`lean-ctx update`, a machine-wide act), then restart the session. No
     agent runs it.
   - on 3.12.5 or later, it is reported as facts the store withheld.
   Nothing is read from an export.
3. **The restored facts are those the listing shows below 30% confidence** (drops "(or the export)").
4. **"What a restore brings back"** ends: listing the whole category at every load is the prevention.
5. **`bootstrap` Step 0.6:** item 2 lists the whole category, page by page; item 3 reports a category over 10
   facts, and a listing that cannot page as in item 2; item 4 drops "(or the export)".
6. The skills keep capability words (DN §D18): "the store's listing", "page by page", "confirmed", "updated". The
   tool forms are in the contract and the scaffolded section.

### §S2 — The scaffolded `AGENTS.md` section (`_render_lean_ctx_section`)

1. **The List bullet:** list the category with `action=recall`, `category=<category>` and `limit=200`. While the
   answer has `→ more: … offset=<n>`, list again with that `offset`. The category is kept to 10 facts. When
   the answer shows fewer facts than its total and has no `→ more` line, report it to the user: on lean-ctx older
   than 3.12.5 with the remediation `lean-ctx update`, then a session restart; otherwise as withheld facts. A
   Track only lists. The export sentences go.
2. **The Rewrite-first bullet** drops "(or the export)".

### §S3 — The contract and the PRD

1. **`contracts/lean-ctx.md` § Knowledge verbs:** four verbs. The list form is `recall` + `category` + `limit`,
   paged with `offset` from the `→ more` line; export is dropped.
2. **§ Pitfalls:**
   - "The listing limit" is rewritten for 3.12.5 and later: a listing shows `limit` facts (default
     `memory.knowledge.recall_facts_limit`, 10, settable in a project's `.lean-ctx.toml`), its header names the
     window, the `→ more` line names the next offset, a withheld fact is not shown, and every listed fact counts as
     recalled. Sources: `RecallWindow`, `recall_local`
     (`rust/crates/lean-ctx-server/src/tools/ctx_knowledge/remember.rs`) and `format_facts_window` (`search.rs`).
   - "Export" is removed.
   - "The archive is bounded and shared" ends: listing the whole category at every load is the prevention.
   - The pitfalls' lead-in names the version each cites: 3.11.4, except the listing pitfall (3.12.17).
3. **§ Project-scoped levers:** "A user who wants a larger category raises the global `recall_facts_limit`
   themselves" goes. The listing passes `limit` itself, and the category is kept to 10 (R2).
4. **Request (g):** **Closed.** lean-ctx 3.12.5's answer: `limit` and `offset` on a category listing, and a
   project-level `recall_facts_limit` (lean-ctx#2248). Its `Status: to file.` goes. The contract's `**Status:**`
   line names (g) among the closed requests.
5. **PRD D5:** the amendment dated 2026-12-11, committed with this spec, records R1–R3 and the measurement. It
   supersedes D5's "only the facts it returns are protected from decay; an export protects none", "the rest is read
   from the export" and "Raising the machine-wide recall limit is the user's option".

### §S4 — A rewrite that changes a fact (R3)

1. **The contract's "Re-confirmation" pitfall** is extended: a same-key `remember` confirms instead of superseding
   when the texts share more than 80% of their words, and keeps the old text unless the new one is longer; it
   answers `Confirmed` either way. A `remember` under a key with no live fact can answer `Skipped` or `Merged …
   into existing [<c>/<other key>]`. Sources as in the Context.
2. **§ Memory gains one rule for a rewrite that changes a fact's text:**
   - it must answer that it updated the fact;
   - an answer that it confirmed the fact may have kept the old text: the fact is removed, then remembered again;
   - that second write must answer that it remembered the fact; any other answer (skipped, merged into another
     fact) is reported to the user;
   - re-confirming a restored fact rewrites the same text, and its confirmed answer is correct.
3. **The scaffolded Rewrite-first bullet** says the same with the tool's words: a rewrite that changes a fact's text
   answers `Updated`; on `Confirmed`, `action=remove` and then `action=remember`, which must answer `Remembered`;
   any other answer is reported to the user. The re-confirmation of a restored fact answers `Confirmed`.

## Non-goals

- Reading the export. No surface states how to read it after this CR.
- A minimum lean-ctx version check in the installer or `init`: the requirements row has no version probe.
- Changing the restore or decay rules.
- The scaffolded `.lean-ctx.toml`: the listing passes `limit` itself, so no project key is added.
- The contract's § Current state stays at 3.11.4; only the knowledge section cites 3.12.17.
- `docs/research/lean-ctx-for-model-b.md` is dated research and stays as it is.
- **Existing projects' scaffolded section** keeps its export text until CR-MDB-055 refreshes scaffolded prose
  (`migrate` does not re-render it, PRD 2026-12-09). Until then the deployed skills' rule governs. The 1.0.0 notice
  tells Crucible.

## Acceptance criteria

- **AC1:** `orchestration-common` § Memory (the three bullets of §S1.1–4) and `bootstrap` Step 0.6 state §S1. Neither
  names an export fallback or the one-listing bound. (Reviewed, not tested: prose.)
- **AC2:** `init` renders, for the root and for a monorepo sub-project, the lean-ctx section with §S2's List bullet:
  `limit=200`, the `→ more` line and its `offset`, the 10-fact bound, and the report with `lean-ctx update` and a
  restart. It names no `action=export`, and the Rewrite-first bullet names no export. Tested from `init`'s output.
- **AC3:** `contracts/lean-ctx.md` lists four knowledge verbs, states the paged listing with its sources, has no
  Export pitfall, no larger-category sentence, and records (g) closed with lean-ctx#2248 on its own heading and in
  its status line. PRD D5 carries the 2026-12-11 amendment. (Reviewed.)
- **AC4:** the pins this CR's edits break are removed or moved, each with a `# MIGRATED at CR-MDB-107` note: prose
  pins removed, assertions on `init`'s output moved to the new behaviour. (Reviewed.)
- **AC5:** `init` renders §S4.3's Rewrite-first bullet: `Updated`, `Confirmed`, `action=remove`, `action=remember`,
  `Remembered`, and the report of any other answer, scoped to a rewrite that changes a fact's text. Tested from
  `init`'s output. The contract's pitfall and § Memory's rule are reviewed.

## Cycles

1. **The scaffolded section (§S2, §S4.3)** — red-green. RED moves the assertions on `init`'s output (in
   `test_project_tools_setup` and `test_lean_ctx_project_config`) to the new behaviour; GREEN renders it.
2. **The rules and the contract (§S1, §S3.1–4, §S4.1–2), no RED** — filed red-green; its RED is vacuous, because
   prose is reviewed, not tested (PRD D6). GREEN edits the prose and removes each prose pin it breaks in the same commit (in
   `test_execution_knowledge_rules`, `test_contracts` and `test_lean_ctx_project_config`).
3. **VERIFY.**
