# CR-MDB-145 — `init` renders a skeleton architecture document and dictionary; `migrate` adds them where missing

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-20 at the SCRUM, restructuring plan step 9). The
gap analysis writes the spec when this change request is taken up.
**Goal:** 2 (every spec serves a goal)
**Type:** feat (scaffold, migrate)
**Points:** 5, the plan's estimate; sized again at the gap analysis.
**Depends on:** none (board-authoritative: read `queue`)
**Labels:** scaffold, migrate, init

## The need

- **Who has it:** every project that adopts Model B.
- **What happens today:** `modelb-axi init` renders no `docs/architecture.md` and no `docs/dictionary.md`. The
  rewritten skills measure every spec against those two documents: `gap-analysis` reads the goals before anything
  else, and `bootstrap` tells the user when either is missing. A new project starts with neither, so its first gap
  analysis has nothing to measure against.
- **Evidence:** Model B's own documents, affirmed by the user on 2026-12-19, and the rules of specification 1 and 2
  (one language; the goals are the measure); decision 11 of `docs/research/DN-restructuring-plan.md`.

## For the gap analysis

- A skeleton holds the headings and what goes under each, never Model B's own goals or words.
- `migrate` adds a missing file and never overwrites one a project has written (CR-MDB-139's rule: write only what is
  missing).
- Where the files are listed: `init`'s plan of files, `--dry-run`, the scaffolded `AGENTS.md`.
