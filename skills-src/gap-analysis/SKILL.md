---
name: gap-analysis
description: The gap analysis that turns a change request's seed into a spec. It closes the triangle of the feature as the user intends it, the code as it stands and the architecture, leaves a one-page record, and ends with a drift check just before the branch is cut. Done by the orchestrator with the user at the SCRUM, before a change request is taken up.
---

# Gap analysis

The gap analysis is a fast task of the SCRUM, done in the interval before a change request is taken up (rule of
building 1). The orchestrator does it with the user. It turns a seed into a spec, so that what is built is what the
user intends and serves the project's goals.

The words used here are the dictionary's. The project's `docs/architecture.md` holds the goals and the rules; this
skill applies them and does not restate them. A project with no architecture document has no goals to measure
against: tell the user before analysing anything.

## The triangle

Three corners are read against each other until they agree.

| Corner | Read from | The question |
|---|---|---|
| The feature | The seed, and the user | What does the user intend, and which goal does it serve? |
| The code | The source, and a run in a `/tmp` sandbox where reading cannot settle it | What happens today, through which entry points? |
| The architecture | `docs/architecture.md`, `docs/dictionary.md`, the earlier decisions | What do the goals, rules and earlier decisions allow? |

A gap is any place two corners disagree. Each gap is settled before the spec is written: by the user's ruling, by a
change of scope, or by naming it out of scope.

## Steps

1. **Read the seed against the goals.** The seed names who has the problem, the goal it serves and the evidence. If
   it serves no goal, or goes beyond the goals, tell the user with the context and the downstream impact; the scope
   goes ahead only with the user's approval. If the change might move the project away from a goal, say so, even as
   an estimate.
2. **Build the entry-point table.** A fresh read-only agent lists every entry point that reaches the code the change
   touches (a command, a hook, an installer step, a rendered file a program reads), with the file and the symbol.
   The orchestrator checks the table against the code; it is the base of the drift check.
3. **Close the triangle.** For each entry point, what happens today, what the user intends, and what the
   architecture allows. While doing so, ask:
   - Is there a smaller change, or a deletion, that meets the need? A criterion that forbids deletion is the user's
     ruling or it is a defect.
   - Where the same behaviour has several implementations, does each one need it, and through which call site?
   - Does every exit path (success, failure, early return, interrupt) behave as intended?
   - Does the change keep the rules the project already keeps (its hooks, its gates, its standing rules)?
   - Is something reported as unused truly unused? Read its history before removing it.

   A choice between designs is the user's. Present it; never settle it in the spec. An absence is concluded only
   from an unfiltered read.
4. **Earlier decisions.** List those the change keeps and those it overrides. An override is named "Override /
   Rationale" and needs the user's consent.
5. **Cases.** List the cases in scope and those out of it.
6. **Points.** Size the change request and re-score it on the board with `cr-plan`. Above 13 points it is split.
7. **Write the page, then the spec.** The page (below) goes into the spec file. The spec is written from it: the
   functionality expected and criteria that can be checked, in the dictionary's words, and nothing of how to build
   it. Post the `gap-analysis` milestone.
8. **AUDIT.** The AUDIT agent reads the spec against the goals and scope (rule of building 9), on a different model
   from the orchestrator's (rule of building 8). It challenges and never adds a criterion: an addition comes back to
   the orchestrator, who settles it with the user. A spec found outside the goals is brought back within them or
   dropped. Where the project has no AUDIT definition yet, a VERIFY agent runs the audit, read-only, under an audit
   brief.
9. **Drift check, just before the branch is cut.** Read what changed on `develop` since the analysis, under the
   entry points the page lists. No change: cut the branch. A change: analyse that part again, and the steps after
   it.

## The page

One page, at the head of the spec, under `## Gap analysis`:

```markdown
## Gap analysis

**Analysed:** <date>, develop at <sha>. **Goal:** <number and name>.

| Entry point | File and symbol | Today | Intended |
|---|---|---|---|

**Kept:** <earlier decisions the change keeps>
**Overrides:** <Override / Rationale, each with the user's consent>
**In scope:** <cases>
**Out of scope:** <cases>
**Points:** <n>
```

## After the branch is cut

- The spec changes only in its status line.
- A spec change found during the work is a miss of this analysis. It is logged naming the corner of the triangle it
  missed, and becomes a patch change request, unless the feature does not work without it.
- A second FIX cycle on one change request stops it for a new gap analysis.
- A change request that is re-scoped is analysed again, from step 1.
