# DN — The restructuring plan

**Status:** RULED by the user, 2026-12-19: every override consented, every decision as recommended, the wave 3
outcomes approved. The wave 3 outcomes are on the board (19 December 2026); the steps are not yet carried out.

The words used here are defined in [the dictionary](../dictionary.md). The goals and rules it carries out are in
[the architecture document](../architecture.md). The evidence is
[the critical review of 19 December 2026](../../audits/2026-12-19-critical-review.md). The dispatcher's rulings are in
[DN-dispatcher-and-routing](DN-dispatcher-and-routing.md) and are not repeated here.

## Purpose

The architecture document states what Model B is for. What Model B ships does not yet follow it: the skills, the
agent definitions, the tests and the code are as the review found them. This plan carries the goals and the rules of
building into those parts, in an order where each step makes the next one cheaper.

It decides nothing the user has not ruled. The rulings it needed are recorded under Overrides and Decisions.

## Specifying

1. **A seed states a need.** It names who has the problem, the goal it serves and the evidence. It holds no
   criteria.
2. **The gap analysis turns a seed into a spec.** It closes the triangle of feature, code and architecture, and
   leaves one page:
   - the entry points that reach the code the change touches;
   - the earlier decisions it keeps, and those it overrides;
   - the cases in scope and out of it;
   - the points.

   The spec is written from that page: the functionality expected and criteria that can be checked.
3. **AUDIT reads the spec against the goals** (rule of building 9). It replaces the spec pre-review.
4. **A drift check runs just before the branch is cut:** what changed on develop, since the analysis, under the
   entry points it listed. No drift, no further analysis.
5. **After the branch is cut the spec changes only for its status.** Its Status line holds the status and nothing
   else. The record of the process is the board's.

## Building

1. **Five role definitions, free of any stack:** RED, GREEN, VERIFY, FIX and AUDIT. What a stack needs (its commands
   and its hazards) lives once, in that stack's skill.
2. **RED** writes the fewest tests that would fail if a criterion's behaviour were removed. It reports, per
   criterion, the test that covers it or why it wrote none, and the detail it chose.
3. **GREEN** makes RED's tests pass. It no longer looks for tests RED did not write.
4. **VERIFY** returns one of two verdicts. FIX is required only for an unmet criterion, a failing test of the
   feature or a broken standing rule. Anything else is one line on a list the orchestrator files or drops. It may
   report a surplus test.
5. **FIX** records its cause: a miss of the gap analysis, a defect in the spec, or a defect in the implementation.
   It may delete a test.
6. **Until the dispatcher runs agents on a second provider,** VERIFY and AUDIT run on Pi with a different model from
   the work they check, and the stronger one (rule of building 8).

## Testing Model B itself

The review counted 124 modules and 6,005 test methods, of which about 2,350 guard text, layout, process or the suite
itself.

| Action | Modules | Methods |
|---|---|---|
| Delete: tests of skill and document wording | 25 | 793 |
| Delete: tests of the process record and of the suite's own detectors | 10 | 372 |
| Merge into four modules: skill shape, command conformance, generator, kept behaviour | 22 | 992, to about 160–200 |
| Trim: mixed modules; coverage, lint and workflow modules | 7 | about 300 removed |
| Add: both security hooks' allow sides, the backup-failure branches, every `fail_direction` value | — | about 30–40 |

- The review's estimate afterwards is about 72 modules and 3,750 methods, with no assertion on production behaviour
  lost. It is an estimate, not a target.
- The docs-only gate and the test-count baselines leave `AGENTS.md`. The coverage check stays, and the generator
  joins the coverage source.
- The release workflow's tests, which read YAML as text, get a second pass after the rest.
- The prune comes first. Until it is done, every change to a skill's wording breaks tests.

## The dispatcher

The rulings and the trial measurements are in DN-dispatcher-and-routing. The plan adds only the order: the routing
configuration, then dispatch on one provider, then providers as configuration, then tokens, budgets and reports to
Crucible. The last waits for Crucible 1.1.0's commands. Stage two, an orchestrator on another harness, is not planned
here.

## Lighter skills

The review measured about 2,785 lines read before a change request's first cycle. Each rewrite below states a rule
once, from the goals, and drops what a tool or a hook already says.

| Surface | Lines today | What changes |
|---|---|---|
| `gap-analysis` | 348 | The triangle, its one-page output and the drift check. The ten dimensions, the 25 rules and the suite baseline step go. |
| `cr-authoring` | 181 | Seed, spec, criterion, override. No rule that a criterion names exact fields. |
| `orchestration-common` and the two role files | 569 | Rules written from the goals. The pre-review, the chores procedure and the deferred-items sweep go. |
| `sub-agent-procedure` | 127 | What every agent does, once. The role definitions cite it. |
| `crucible` and the six imported bundles | 1,233 | Who runs which command and when. Flags come from the client's help (rule of building 7). |
| `git-workflow` | 417 | Branches and commits. The release mechanics move to a reference read at a release. |
| `bootstrap`, `shutdown` | 751 | The steps only. The interpreter check and the knowledge rules shrink to what the tools do not say. |
| `AGENTS.md` | — | Testing shrinks to how to run the suite and the gate. |

The rule on reading an envelope whole exists because lean-ctx reshapes command output. Whether lean-ctx can pass
those commands through untouched is measured from its help before that rewrite. If it can, the rule goes.

## The old record

- The PRD and the earlier design notes are frozen as history, each with one line at its head saying so and pointing
  to the architecture document. They take no further amendments.
- A new ruling is dated in the architecture document's History. A new design gets a design note.

## Wave 3

`next` gives CR-MDB-141. Every open change request in the wave is a seed. Outcomes, approved by the user on
19 December 2026:

| Change request | Outcome |
|---|---|
| 141 Crucible 1.0.0 doc-sync | Closed. Prose: its content is folded into the rewrite of the `crucible` skill. |
| 142 workflow rules from Crucible 1.0.0 | Closed. Overtaken by the architecture document and the skill rewrites. |
| 054 workflow lessons | Closed. Prose: read once at the rewrite of the orchestration rules. |
| 051 reference hygiene, 140 test hygiene | Closed. Overtaken by the prune. |
| 049 permission policy | Re-scoped to one small change: the renderer allows `ctx_call`, `ctx_execute` and `lean_ctx`. |
| 129 harness roster | Closed. Overtaken by the routing configuration. |
| 131, 134, 137 per-harness agents | Closed. Overridden by the dispatcher (ruled 19 December). |
| 130, 133, 136 hook shims | Held until stage one has measured what agents do without hooks. |
| 132, 135, 138 worktrees, wake, migrate on each harness | Held for stage two. |
| 128, 050, 055, 098 | Kept. Each goes through its gap analysis and AUDIT, and may be re-scoped or closed there. |
| 074, 080, 102 project type, Go, electronics | Held until a goal covers them (user ruling). |
| 097, 101 Chrome relay timeout, SoL-Pi status skill | Held until a goal covers them (user ruling). |

## The order of work

Chores first, because they are prose or tests and change nothing a project's code does. Points are estimates; each
change request is sized at its gap analysis.

| Step | Kind | What | Points | Goal |
|---|---|---|---|---|
| 1 | Chore | Delete the 35 modules that test wording, process and the suite. Remove the docs gate and count baselines from `AGENTS.md`. | — | 4, 5 |
| 2 | Chore | Merge 22 modules into four; trim the rest; second pass on the release workflow's tests. | — | 4 |
| 3 | Chore | Add the tests on hook decisions and destructive failure paths. | — | 4 |
| 4 | Chore | Rewrite `gap-analysis` and `cr-authoring`. | — | 2, 3 |
| 5 | Chore | Rewrite the orchestration rules, `model-b` and the sub-agent procedure. | — | 3, 5 |
| 6 | Chore | Lighten `crucible`, `git-workflow`, `bootstrap`, `shutdown` and `AGENTS.md`. | — | 5 |
| 7 | Chore | Freeze the PRD and the earlier design notes. | — | 5 |
| 8 | Change request | Five stack-free role definitions and one stack skill per stack. | 8 | 1, 4 |
| 9 | Change request | `init` renders a skeleton architecture document and dictionary; `migrate` adds them where missing. | 5 | 2 |
| 10 | Change request | The permission renderer allows the three lean-ctx tools. | 2 | 5 |
| 11 | Change request | The routing configuration, and its questions at `init`. | 5 | 6 |
| 12 | Change request | Dispatch on one provider: start lean, confined, the turn confirmed, role and brief in the first prompt. | 13 | 6 |
| 13 | Change request | Providers as configuration: a second vendor's program, and Pi with a local model. | 8 | 6 |
| 14 | Change request | Tokens counted, budgets enforced, sessions reported to Crucible. | 8 | 6 |
| 15 | Change request | The skills dispatch through the dispatcher; Pi's own agent definitions retire. | 5 | 5, 6 |
| 16 | — | The kept wave 3 change requests (128, 050, 055, 098), each through its gap analysis and AUDIT. | — | — |

- Steps 1 to 7 are done on develop, each reviewed by the user before it lands. Steps 1 to 3 each end with a full
  gate run and the coverage check.
- Steps 8 to 15 are 54 points. Each spec is audited before it is built.
- The indices are read after step 8, and again after step 12.

## Overrides

The user consented to each on 19 December 2026.

| Override | Of | Rationale |
|---|---|---|
| Role definitions are no longer generated per stack | The stack by role generation in the PRD and `AGENTS.md` | 71% of a definition is the same across stacks; the cross-product multiplies text, and 43 test modules pin it. |
| A fresh agent builds the gap analysis's entry-point table | The gap-analysis skill's rule that the analysis is never delegated | With the pre-review gone, nobody but the author checks a spec against the code. |
| No test-hygiene change request per release | The user's ruling of 30 October 2026 | The rules of building stop the surplus at its source; a standing clean-up admits the rules over-produce. |
| No docs-only gate | The user's ruling of 29 October 2026 | Prose is never tested (rule of building 3). |
| The Crucible bundles are reduced, and no doc-sync follows a Crucible release | `CRUCIBLE-HANDOVER.md` | Model B does not explain its tools (rule of building 7). |
| The PRD is history, not the design contract | `AGENTS.md` | It is an amendment log; the architecture document states the goals. |
| `modelb-axi dispatch` may run in Model B's own tree | The user's rule that `modelb-axi` never runs on Model B | Model B dispatches its own agents; the verb renders nothing into the project. |

## Decisions

Ruled by the user on 19 December 2026, each as recommended. The dispatcher's wave, steps 11 to 15, is in release
1.1.0 (decision 15).

1. **Who performs the gap analysis.** Recommended: the orchestrator, with the user, at the SCRUM; a fresh read-only
   agent builds the entry-point table. Alternative: the orchestrator alone.
2. **The seed and the analysis's output.** Recommended: as under Specifying. Where the one page is kept (with the
   board's gap-analysis milestone, or beside the spec) is measured from the client's help.
3. **Agent definitions.** Recommended: five stack-free definitions and a stack skill per stack; rendered output is
   no longer committed.
4. **Spec edits after the branch is cut.** Recommended: status only. Anything else is logged as a miss, naming the
   corner of the triangle, and becomes a patch change request unless the feature does not work without it.
5. **A second FIX cycle on one change request.** Recommended: it stops the change request for a new gap analysis.
6. **"The rules bind as written", chores and the hygiene change request.** Recommended: one sentence stays (the
   orchestrator follows the rules and raises a conflict with the user); a chore is what the dictionary says, with no
   procedure of its own; the per-release hygiene change request ends.
7. **The prune as chores or as change requests.** Recommended: chores, as the dictionary reads, since tests do not
   ship. Alternative: change requests, so the work is sized and shows on the board.
8. **Who reviews a rewritten skill.** Recommended: the user, on a diff, before it lands.
9. **The PRD and the design notes.** Recommended: frozen as history.
10. **Rulings and overrides as board milestones.** Recommended: not yet; they take the dispatcher's reporting path
    when it exists.
11. **Adopting projects' architecture document and dictionary.** Recommended: step 9, and bootstrap says when either
    is missing.
12. **Rules a hook enforces, in another vendor's session.** Recommended: in stage one the brief states the rule and
    the dispatcher confines the agent; breaches are counted; the hook shims are decided from that count.
13. **The routing configuration: tracked, or per machine.** Recommended: per machine, since plans are personal,
    written by the questions at `init`.
14. **The Crucible bundles.** Recommended: reduced under rule of building 7, and Crucible told before it is done.
15. **Releases.** Steps 1 to 10 are release 1.1.0; the dispatcher, steps 11 to 15, is the wave after, also in
    1.1.0 (user ruling).
16. **Wave 3.** The outcomes in the table above, and the closing of the overtaken change requests on the board.

## Possible drift

Told to the user under rule of specification 3; each is an estimate.

- **The dispatcher is the largest new build** (34 of the 54 points). It serves goal 6 and could work against goal 5
  if its configuration and reports grow. The check is the lines an orchestrator reads, measured again after step 15.
- **The stack and skill change requests** (074, 080, 102, 097, 101) name none of the six goals. They add to what
  Model B gives a project. Under rule of specification 5 they need the user's approval as scope, or a goal that
  covers them. The user ruled that they are held until a goal covers them.
- **Seven of the sixteen steps are chores,** so most of the restructuring passes through no RED, GREEN or VERIFY.
  That follows rule of building 3. The user's review of each rewrite is the only check on it.

## Traceability

Every finding of the review, with what settles it. "Rule" is a rule of building; "Step" and "Decision" are this
plan's. The audit file is retired once every row has been carried out.

### Reviewer 1: agent definitions

| Finding | Outcome |
|---|---|
| F1 RED's goal is "comprehensive" | Rule 5; step 8 |
| F2 every spec item multiplied by four assertion classes | Rule 5; step 8 |
| F3 RED asserts exact names from the spec | Rules 2 and 4; step 8 |
| F4 GREEN audits for missing tests | Rule 5; step 8 |
| F5 adding a test is free, deleting needs the user | Rule 5; steps 5 and 8 |
| F6 "prove both ways" and the count check | Step 8: the count check goes |
| F7 tier choice has no cost rule | Rule 5 |
| F8 VERIFY's report presupposes findings | Rule 6; step 8 |
| F9 two non-blocking tiers | Rule 6; step 8 |
| F10 a finding's admission test lets style in | Rule 6; step 8 |
| F11 a seven-part mandatory checklist | Rule 8; step 8 |
| F12 VERIFY cannot call a test surplus | Rule 5 |
| F13 VERIFY can create contract mid-CR | Rule 6; decision 4 |
| F14 FIX is always available | Rule 6; goal 3 |
| F15 the templates restate what they cite | Step 8 |
| F16 tier guidance goes to every role | Step 8 |
| §5 generation is the wrong tool | Decision 3; step 8 |

### Reviewer 2: workflow skills

| Finding | Outcome |
|---|---|
| A1 sentence to criterion to assertion | Rules 2 and 5; step 4 |
| A2 four artefacts per public symbol | Rule 5; step 4 |
| A3 three dimensions exist to add criteria | Rule 1; step 4 |
| A4 no skill says when a test is warranted | Rule 5 |
| A5 a spec silent on how is treated as a defect | Rule 2 |
| A6 completeness bias and the deferred sweep | Rule of specification 5; step 5 |
| A7 a finding leaves no trail | Decision 2 |
| A8 the pre-review looks only for missing things | Rule 9 |
| B1 the triangle has the wrong third corner | Step 4 |
| B2 the ten dimensions | Step 4 |
| B3 the 25 rules | Step 4 |
| B4 the author analyses its own spec | Rule 9; decision 1 |
| C1 "the rules bind as written" | Decision 6 |
| C2 the pre-review machinery | Rule 9; step 4 |
| C3 the status flip stated four times | Step 5 |
| C4 the chores procedure | Decision 6; step 5 |
| C5 a hygiene change request per release | Decision 6 |
| C6 text gating text | Rule 3; step 1 |
| D1 the crucible skill restates the client's help | Rule 7; step 6 |
| D2 the envelope rule fights lean-ctx | Step 6, after the measurement |
| D3 the knowledge rules work around the store | Step 6 |
| D4 prose repeats the hooks | Step 6 |
| D5 bootstrap repeats the client's interpreter choice | Step 6 |
| D6 release mechanics in a skill every CR loads | Step 6 |
| D7 a stale line on electronics | Step 5 |
| E rules stated in several places | Steps 4 to 6 |
| F1 FIX is a planned kind | Rule 6; step 5 |
| F2 VERIFY may add contract | Rule 6; decision 4 |
| F3 spec edits on the branch are normal | Decision 4 |
| F4 the board makes FIX the cheapest change | Building 5; asked of Crucible if the client cannot hold a cause |
| F5 no feedback loop | The indices; decision 4 |

### Reviewer 3: the design record

| Finding | Outcome |
|---|---|
| F1 the record states no goal | The architecture document |
| F2 the gap analysis has no architecture or goal corner | Step 4 |
| F3 FIX is the usual last cycle | Rule 6; step 5 |
| F4 every criterion is an executable test | Rules 3 and 5 |
| F5 no test strategy | Rule 5 |
| F6 the PRD is an amendment log | Decision 9; step 7 |
| F7 the design notes are journals | Decision 9; step 7 |
| F8 rulings recorded and not carried out | This table |
| F9 CR-142 moves detail to the brief | Rule 2; 142 closed |
| F10 the stream is repair and plumbing | The value index; Possible drift |
| F11 the test tracker writes the workflow's rules | Decision 14 |

### Reviewer 4: Model B's tests

| Finding | Outcome |
|---|---|
| F1 prose is tested | Rule 3; step 1 |
| F2 the guard rule was adopted and nothing pruned | Step 1 |
| F3 guards that guard guards | Step 1 |
| F4 tests pin the process record | Step 1 |
| F5 generated output is committed, then pinned | Decision 3; step 8 |
| F6 coverage is one number; the thin spots are the harmful ones | Step 3 |
| F7 about 800 tests read the workflow's YAML as text | Step 2 |
| F8 tests are coupled across change requests | Step 2 |

### Reviewer 5: when a test is written

| Finding | Outcome |
|---|---|
| F1 RED's goal is a maximiser | Rule 5; step 8 |
| F2 four assertion kinds read as four tests | Rule 5; step 8 |
| F3 addition is free, removal a ceremony | Rule 5; steps 5 and 8 |
| F4 VERIFY can only ask for more | Rule 5; step 8 |
| F5 "assert outputs exactly" against "never pin prose" | Rule 4 |
| F6 CR-142 relocates the detail | Rule 2 |
| F7 tiers defined by mechanism | Rule 5 |
| F8 the java stack skill contradicts the pyramid | Step 8 |
| F9 counts treated as status | Step 1 |
| F10 the gap analysis adds test work and removes none | Rule 1; step 4 |
| §8 a test budget per added line | Dropped: no targets are set (Indices) |
| §8 BDD and regression-pin tiers | Dropped: rule 5 has three tiers |

### Reviewer 6: the gap analysis

| Finding | Outcome |
|---|---|
| F1 the wrong triangle | Step 4 |
| F2 the seed-to-spec step is undefined | Decision 2; step 4 |
| F3 the analysis has no required output | Decision 2; step 4 |
| F4 the author checks its own draft | Decision 1; rule 9 |
| F5 the pre-review grows the spec | Rule 9 |
| F6 FIX is a designed stage | Rule 6; step 8 |
| F7 VERIFY may reopen design | Rule 6; decision 4 |
| F8 the rules on mid-CR edits contradict | Decision 4; step 5 |
| F9 the Status line is a log | Specifying 5; step 4 |
| F10 the analysis starts with the suite | Step 4 |
| F11 incentives push analysis late | Rule 6; points set at the gap analysis |
| F12 Crucible's evidence, and last-mile check against redesign | Specifying 2 and 4 |
| P-A two steps, each with one job | Decision 2 |
| P-B who performs it | Decision 1 |
| P-C retire the pre-review | Rule 9 |
| P-D make FIX the exception | Rule 6 |
| P-E one rule on mid-CR edits | Decision 4 |
| P-F measures the board could show | The indices; shown when Crucible 1.1.0 lands |
