# CR-MDB-145 — `init` renders a skeleton architecture document and dictionary; `migrate` adds them where missing

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-20 at the SCRUM, restructuring plan step 9). The
gap analysis writes the spec when this change request is taken up.
**Goal:** 2 (every spec serves a goal)
**Type:** feat (scaffold, migrate)
**Points:** 5, the plan's estimate; sized again at the gap analysis.
**Depends on:** none (board-authoritative: read `queue`)
**Labels:** scaffold, migrate, init

## Gap analysis

**Analysed:** 2026-12-29, develop at 521ab45. **Goal:** 2 (every spec serves a goal: a new project's first gap
analysis has goals to read). **Ruled by Mainline - Genesis, the user's delegate
for design: G1(a), G2(a) (Sandesh #3537).**

**As ruled.** The architecture skeleton carries Model B's rules of specification and of building as the adopted
method, with one line of guidance for each section the project owns; the dictionary carries Model B's workflow words,
with room for the project's domain words. Each shared section has one authoritative source in Model B, packaged in
the wheel. Every rendered copy names the Model B version it came from, so a reader can tell the adopted snapshot from
the current rules. The project owns its copy and may amend it; nothing refreshes it. `init` and `migrate` keep every
existing file, including when only one of the two is there.

**Found for the build:** the one source today is Model B's own `docs/architecture.md` and `docs/dictionary.md`, and
`docs/` is not in the wheel. Packaging it is a new asset root in `pyproject.toml`'s `force-include` (AGENTS.md:
"any new asset root must be added there or it will not ship"). Ruled (Sandesh #3539): an explicit allowlist of the two adopted
assets, or of their shared sections derived from them, never `docs/` as a whole, so no other project record ships.

**To verify:** the built wheel's contents (the two assets and nothing else of `docs/`); a clean install from the
wheel, with no repository; `--dry-run` planning exactly what a run writes;
each partial case (only the architecture document, only the dictionary); a second run that changes nothing and keeps
local edits.

| Entry point | File and symbol | Today | Intended |
|---|---|---|---|
| `init`'s plan of files | `modelb_axi/scaffold.py` `plan_files` (walked by `--dry-run` and the emission) | No `docs/architecture.md`, no `docs/dictionary.md` | Both listed, at the root only |
| `init`'s writes | `modelb_axi/scaffold.py` `run_init`, beside the `CHANGELOG.md` write | `CHANGELOG.md` is the precedent: written in a starting form, and one already present is the project's own, never overwritten, recorded as unmanaged | The two skeletons written the same way |
| `migrate` | `modelb_axi/scaffold.py` `run_migrate` | Adds nothing of the kind | Adds either file only where it is missing (CR-MDB-139's rule), never touching one present; `--dry-run` plans it |
| The scaffolded `AGENTS.md` | `modelb_axi/scaffold.py` `_render_agents_md` | Names neither | Names both as binding above it, as Model B's own does |
| `bootstrap` | `skills-src/bootstrap/SKILL.md` step 3 | Tells the user when either is missing | Unchanged; after this, only a project that deleted one is told |
| `gap-analysis`, `model-b` | `skills-src/gap-analysis/SKILL.md`, `skills-src/model-b/SKILL.md` | Read both; say the architecture document holds "the rules of specification and building" | Unchanged, or per G1 |

**Found:** Model B's rules of specification and of building, and its workflow words (change request, cycle, wave,
chore, …), live only in Model B's own `docs/architecture.md` and `docs/dictionary.md`, which are repository-local and
not in the wheel. The skills of every project use those rules and words and say the project's two documents hold
them. So a skeleton of headings alone leaves a new project with no copy of the rules it is held to (G1, G2).

**Kept:** CR-MDB-058's `CHANGELOG.md` pattern; CR-MDB-139 (write only what is missing); the documents change only by
the user's ruling; rule of building 3 (the skeletons' text is prose: tests assert the files written and never
overwritten, not their wording).
**Overrides:** none.
**In scope:** both files at `init` and `migrate`, `--dry-run`, the scaffolded `AGENTS.md`. **Out of scope:** filling
in a project's goals (the user's, at its first SCRUM); sub-projects (the root only).
**Points:** 5.

**The choices as they were put (Sandesh #3536), ruled as above:**

- **G1, the architecture skeleton.** (a, recommended) Empty sections for what is the project's (purpose, goals,
  indices, principles, parts), each with one line on what goes there; and Model B's rules of specification and of
  building rendered in full as the method the project adopts, which its user may amend by ruling. (b) Headings only,
  with no rules: smaller, but the rules every skill cites exist nowhere in the project.
- **G2, the dictionary skeleton.** (a, recommended) Two parts: Model B's workflow words, rendered as the method's,
  and an empty part for the project's own domain words, with one line on how an entry is written. (b) The empty part
  only: the skills' words then have no definition in the project.
- Either (a) makes the shipped copy of the rules and words a rendered asset, so a later change to Model B's own
  documents reaches projects only by `migrate`, which never overwrites: an existing project keeps the copy it was
  given.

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
