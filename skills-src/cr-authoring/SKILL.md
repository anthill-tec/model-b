---
name: cr-authoring
description: How a change request is written and filed — the seed, the spec and its acceptance criteria, overrides, filing on the Crucible board (which holds the queue), waves, releases, closing, and the design documents a project keeps. Use for change requests, seeds, specs, acceptance criteria, overrides, the queue, design notes, and the CReq/CRes library pattern.
---

# Writing change requests

The words are the dictionary's. The project's `docs/architecture.md` holds the goals and the rules of specification;
this skill applies them. The user is the primary author of every document; the orchestrator is co-author.

## The documents

| Document | Where | What it holds |
|---|---|---|
| Architecture document | `docs/architecture.md` | Purpose, goals, rules, principles and parts. Changes only by the user's ruling, dated in its History. |
| Dictionary | `docs/dictionary.md` | The project's words, one meaning each. |
| Change request | `docs/changes/CR-<ACRONYM>-NNN-<slug>.md` | One seed, then one spec. |
| Design note | `docs/research/DN-<topic>.md` | A design too large for one change request: the options, the choice and why. |

A PRD or an older design note, once frozen as history, takes no further amendments. A new ruling is dated in the
architecture document's History; a new design gets a design note.

## The seed

A change request is filed as a seed. A seed states a need and holds no criteria:

- **who has the problem**, and what happens today;
- **the goal it serves**, by number. A need that serves no goal is told to the user with its context and downstream
  impact, and is filed only with the user's approval as scope;
- **the evidence**: what was seen, where and when.

It may end with notes for the gap analysis. Its status line reads `PENDING — SEED`.

## The spec

The gap analysis (the `gap-analysis` skill) writes the spec into the same file, from its one-page record, when the
change request is taken up. The file then holds, in order:

1. the title and the front matter: `**Status:**`, `**Goal:**`, `**Type:**`;
2. `## Gap analysis`: the page the analysis leaves;
3. `## Functionality`: what the system does once the change is in, in the dictionary's words;
4. `## Acceptance criteria`: a numbered list;
5. `## Out of scope`.

A spec says what must be true and how to check it, never how to build it. Names, formats and ordering beneath the
criteria are the contract, which RED chooses and its tests state.

## Acceptance criteria

- **Each can be checked and found true or false** by observing the system: a file written, an exit code, a key, an
  envelope field, a fact a person is told.
- **What a program consumes is stated exactly; what a person reads is stated as the fact it carries,** never its
  wording.
- **A criterion on prose** (a skill, a document, a comment) is marked `(reviewed, not tested)`. VERIFY reads it; no
  test is written for it.
- **A criterion that forbids deleting something** is the user's ruling, or it is a defect.
- Each criterion serves the spec's goal. Nobody ticks the list: VERIFY reports against it.

## Overrides

A change to behaviour that an earlier change request or ruling fixed is named in the spec as **Override /
Rationale**: what it overrides, and why. It needs the user's consent before the spec is approved.

## After the branch is cut

The spec changes only in its status line. A scope change found during the work becomes a patch change request,
filed on the board and sequenced after its parent with `cr-depends`; the parent is not held for it.

## Filing on the board

The Crucible board holds the queue and every change request's state; `docs/changes/` holds the specs. Statuses are
read from the board, never kept in a file. Each verb's flags are in the client's help.

- **Id:** `CR-<ACRONYM>-NNN`, the next number free in both the board's `queue` and `docs/changes/`.
- **Filing:** commit the seed, then `cr-plan` (title, release, wave and `--points`), `cr-depends` (the whole
  dependency set) and `wave-sequence` (the wave's whole order, since each call replaces it).
- **Points:** 1, 2, 3, 5, 8 or 13. Larger work is split before it is filed.
- **Titles:** the file's title and the board's agree; a changed title is re-posted with `cr-plan` the same day.
- **Superseded or void:** `cr-supersede` moves the work to its successor; `cr-void` ends it with the reason. The
  spec's status line follows.
- **Release membership is the user's call.** In a project with no release yet, the first filing asks the user for a
  target date for `0.1.0`, recorded with `release-propose`.
- **A wave** groups change requests up to a pause for review. **A release** is an event at a wave's end, never a
  change request; its procedure is in `git-workflow`.
- **No board** (Crucible absent): the spec file alone, the id taken from `docs/changes/`. **Unregistered** (an empty
  `CRUCIBLE_PROJECT_KEY`): do the project's setup first, then file.

## Change request or chore

A change request changes how what ships behaves. A chore changes prose, or what does not ship, and is done on
`develop` without a spec. When the line is unclear, ask the user.

## Closing

Before the merge, the status line becomes `COMPLETED (shipped YYYY-MM-DD on <branch>)`, the branch's last commit.
After the merge, `cr-close --commit <merge sha> --agent <id>` closes the change request on the board and posts its `cr-merged`
milestone.

## Citing code

Code is cited by symbol and file, `` `compile_wiring` (modelb_axi/hooks.py) ``, never by line number.

## CReq and CRes

For a shared library and its consumers (requests written to the library, answers written back): see
[references/creq-cres.md](references/creq-cres.md).
