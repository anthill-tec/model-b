# DN — Performance indicators, change request classes, and what is a tool

**Status:** DRAFT 2026-12-23, from the workflow SCRUM; rulings R1–R6 recorded 2026-12-29 (the review page
`.lavish/workflow-kpis.html`). It records what the user has agreed and ruled, what the past work measured, what
Crucible can supply, and what is still proposed. Wording for the architecture document binds only once the user
changes that document.

The words used here are defined in [the dictionary](../dictionary.md). The goals it serves are in
[the architecture document](../architecture.md), chiefly goals 3 and 5.

## Why

The workflow slows the agents and the project. Newer models keep their context and judgement with fewer guardrails.
Before the queue is built, Model B should become faster, better and cheaper to run.

## Agreed by the user, 2026-12-23

1. **Effort goes into design.** A precise specification up front is what lets agents build in parallel at a scale
   people cannot. The design side of the workflow needs a better definition.
2. **A change request is classed by risk:** simple or complex.
3. **Points measure the level of effort,** and effort moves with risk and with the amount of change expected.
4. **Performance indicators are agreed first,** so that telemetry can be processed into them, and they inform the class
   of a change request while it is being written.
5. **Tool or description is a design decision.** For each rule, the design says which part a tool enforces and which
   part is written in a skill or an agent definition.
6. **The escalation rules are to be refined:** what the user rules on, and what is only reported.

## What the past work measured

From git, the board and the Pi session logs, August to December 2026. Costs are the list prices the harness logged.
They are not what a subscription plan charged.

| Measure | Value | Basis |
|---|---|---|
| Change requests with a FIX agent | 35 of 41 (85%) | Board runs, cycles 300 to 468 |
| The same, at 5 points or fewer | 13 of 17 (76%) | As above |
| The same, at 8 points or more | 22 of 22 | As above |
| FIX ran although VERIFY's verdict approved | about 12 | VERIFY reports, sorted by a text match |
| Build time, first branch commit to merge | median 1.9 h | 110 merged change requests |
| Seed committed to branch cut | median 39 h, waiting included | 110 merged change requests |
| Cost in the build window, by points | 5: $22. 8: $42. 13: $51 (medians) | 97 change requests |
| Orchestrator's share of all cost | $4,026 of $6,667 (60%) | Session logs |
| Orchestrator's context per turn | median 311,000 tokens | Session logs |
| Cost outside the build windows | 48% | Session logs. Design, chores, releases and reviews together |
| Questions asked of the user | 873. The recommended answer was chosen for 86% of the 613 that could be matched | Session logs |
| Time spent waiting for those answers | 104 h, median 1.2 minutes | Waits over 8 h left out |
| Spec length, oldest third to newest third | 1,175 to 2,293 words (medians) | Git |

What it says:

- **Points predict rework and cost,** in two bands. At 8 points and above every change request had a FIX, at about
  twice the cost. Below that, 2, 3 and 5 points do not separate.
- **Paths touched did not predict rework.** Touching a contract, a destructive command or a publishing file made little
  difference to whether a FIX ran. Those tests measure how much harm a mistake does, not how likely one is. Both are
  part of risk, so the class needs both.
- **Longer specs did not reduce rework.** Specs nearly doubled in length while fix commits rose. This shows no cause,
  since later change requests may have been harder, but better design cannot mean more words.
- **The orchestrator is the largest cost,** because every turn carries a long context.
- **Some FIX cycles were not needed.** Rule of building 6 already forbids a FIX for a finding that breaks nothing. No
  change request has yet run under it.

What it cannot say: design time alone. The logs do not separate design from chores, releases and waiting. The first
indicator below needs an event at the start and end of each gap analysis.

## Rulings of 2026-12-29

Given on the review page; every ruling was answered.

| # | Question | Ruling |
|---|---|---|
| R1 | The KPI list as version 1 | Accepted: the fourteen below |
| R2 | Cost per point instead of cost per accepted criterion | Report both and compare |
| R3 | The two-part class rule | Accepted, on trial for one release |
| R4 | How code quality is benchmarked | Against Model B's own last release, and only on the code a change request touched |
| R5 | Publish the KPIs to Crucible | Ask Crucible for a KPI record per change request and per release, with a further grouping by wave |
| R6 | The tool or description map | Accepted |

The user has also delegated design arbitration and release sequencing between Model B and Crucible to Mainline -
Genesis (Sandesh #3427, #3428, #3429). Under its ruling, KPI refinements are kept apart from the current queues and add
no scope to them (#3442).

## Indicators, version 1 (R1)

They extend the indices in the architecture document. They are read together, never one alone: any single number can
be improved by making another worse. They are signals for the SCRUM, and no merge depends on them. The values are
Model B's own history, from the review page.

| ID | Indicator | Computed as | Value | Source |
|---|---|---|---|---|
| F1 | Build time | Hours from the plan's first cycle activated to the change request closed | 1.9 h (median of 110, by git) | Crucible plans, now |
| F2 | Design time | Active time from the start of the gap analysis to the approved spec | Not measured; at most 39 h seed to branch, waiting included | Crucible 1.1.0 `orchestrator-event` |
| B1 | First-pass yield | Merged with no FIX cycle and no late spec edit, over all merged | 5 of 41 (12%) | Board; `cr-close --late-spec-edits` in 1.1.0 |
| B2 | Repair rate | Change requests a later one had to correct, over all merged | Not measured | `cr-plan --corrects` in 1.1.0 |
| Q1 | Complex functions | Functions with more than 10 independent paths (ruff C901), over all functions | 44 of 837 (5.3%) | Crucible lint, once Model B's rule set selects C901 |
| Q2 | Duplicated code | Runs of 6 lines found more than once, over all runs of 6 lines | 5.1% | Model B |
| Q3 | Largest module | Lines of the largest production file, as a share of all production code | 4,301 lines (24%), `scaffold.py` | Near from Crucible: coverage's per-file totals give executable lines of the covered files, not lines of code (#3411); exact, Model B |
| Q4 | Test weight | Lines of test code per line of production code | 3.5 | Model B: Crucible's coverage would need the test files measured (#3411), and Model B's coverage `source` excludes `tests/` |
| Q5 | Coverage | Lines run by the tests, over all lines | 94.9% | Board runs |
| C1 | Cost per point, and per accepted criterion (R2) | Cost in the build window, over the change request's points; and over its criteria met | $3.9 to $5.2 a point | `session-spend`; `activity` in 1.1.0 |
| C2 | Orchestrator's share | Orchestrator cost over all cost | 60% ($4,026 of $6,667) | `session-spend`, once the orchestrator is reported |
| A1 | Questions per change request | Questions asked of the user, over merged change requests | 9.0 | `orchestrator-event` in 1.1.0 |
| A2 | Questions with a predictable answer | Answers that took the recommendation, over answers where one was offered | 86% (527 of 613) | `orchestrator-event` in 1.1.0 |
| A3 | Class accuracy | Simple change requests that needed a FIX or became complex, over all simple ones | Starts with the first classed change request | The class, posted as an `orchestrator-event` on the change request |

- **F1 comes from Crucible's plan, not git** (Crucible #3408, accepted #3409). It differs from the git figure by about
  ten minutes as a rule. Model B keeps no second copy of what a tool holds.
- **A2 measures the escalation rules:** a question whose recommendation is nearly always taken is a decision the
  orchestrator could make and report.
- **Q1 needs a change to Model B:** `pyproject.toml`'s `[tool.ruff.lint]` selects no C901 today. Adding it is a change
  request's work, after the hold.
- **What attaches to a model** (agreed with Crucible, #3426): cost belongs to one session, jointly by role, provider,
  model and effort. B1, B2 and A3 belong to the change request, and so to the mix of models that made it; none is a
  model's figure. C1 by model is that model's share of the cost, not its own cost per criterion.
- **Cost bases are never added together:** billed, notional (list price on a plan), unsaid, and the harness's own
  figure. A missing cost reads `unpriced`, never 0.
- **The orchestrator's own cost:** an orchestrator the dispatcher starts is reported like any agent; a Mainline started
  directly may have one authorized usage reader bound to its session (Genesis #3493; `DN-dispatcher-and-routing.md`
  § The contract with Crucible, point 8). Until one exists, C2 rests on what is reported by hand, and reads unknown
  where nothing is.

### Where each indicator comes from

```mermaid
flowchart LR
  D["Dispatcher<br/>(Model B, CR-MDB-147/149, planned)"] -->|sessions, spend, billing, effort| K[Crucible client]
  O[Orchestrator] -->|class, late spec edits, corrections,<br/>gap-analysis start and end, questions| K
  R[Role agents] -->|test runs, lint| K
  K --> S["Crucible server: records and activity<br/>(1.1.0, not shipped)"]
  S -->|read through the client| T["KPI tool<br/>(Model B, R6, planned)"]
  Q["Q2, Q4, Q3 exactly, and the touched-files comparison<br/>(Model B, R4)"] --> T
  T -->|indicators with evidence| M[SCRUM: the orchestrator recommends, the user rules]
```

How sessions are reported is the dispatcher's, in [`DN-dispatcher-and-routing.md`](DN-dispatcher-and-routing.md) §
The contract with Crucible, which links Crucible's authoritative contract. Nothing here repeats its definitions.

Crucible can give every indicator but Q2, as recorded or derived (#3411), with two limits for Model B: Q3 only near,
and Q4 only if coverage measured the tests, which Model B's does not; its 1.1.0 `activity` computes
cost, criteria, first-pass yield, repair rate and rulings (#3395). What Model B must report for them, through the
client: billing and effort on every session, the class, late spec edits, declared corrections, the gap analysis's
start and the spec's approval, and the questions asked. Model B measures Q2 and Q4, Q3 exactly where coverage's
executable lines are not close enough, and the comparison with the last release on the files a change request
touched (R4).

**What cannot be rebuilt later.** The class must be posted when the spec is written: a class judged after the outcome
is biased, so A3 has no honest history. The gap analysis's start is marked nowhere today, so F2 has none either. A
session not reported has no record on the board; the Pi session logs keep cost and tokens locally, but not effort or
billing as a report would. Crucible drops the oldest runs when its cap is set, with their coverage and lint, so Q1
and Q5 history is read at each release; a session's blocked stretches can expire too, so F2's active time is read
while they last (Crucible #3479, via Genesis #3480). Billing and effort are given at a session's start, since they are
not added later. A figure that is not available reads as unknown, never as 0, in every indicator. Code quality (Q1 to Q4), late spec edits, the spec's approval and F1 can be
rebuilt from git and the plans at any time.

### Asked of Crucible (R5)

Negotiated with Crucible (#3412); none is in a release yet, and all stay outside current commitments until the user
settles release scope (#3428):

1. A build-time index and a design-time index (F1, F2), per change request, with the median per wave and release:
   approved for 1.2.0 as CR-CRU-349.
2. The class of a change request on `cr-plan` (R3 is now accepted): deferred until the trial has evidence.
3. Named numbers posted per run, change request, wave and release (name, value, unit, commit or release), for the
   code-quality indicators (R4 is now accepted, so this request stands): approved for 1.2.0 as CR-CRU-350.
4. KPI records grouped by wave as well as by change request and release (R5's note).

Crucible proposed the time indices for 1.1.0 (about 3 points) and the class and named numbers for 1.2.0 (about
8 points) (#3424). Release scope and points are the user's.

**Approved for Crucible 1.2.0** by the user (Q05, Genesis #3513, confirmed #3518): the time indices, as
CR-CRU-349 (build time from the first cycle's start to the close; design time from the gap analysis's start to the
spec's explicit approval, elapsed and active apart, unknown where the start was not reported), and a project's own
measurements, as CR-CRU-350. Their points, 3 and 5, are estimates. The class in Crucible's store waits for the R3
trial's evidence, and quality by model and effort for comparable observations of more than one model (#3525); until then the class is posted as an
event on the change request. Nothing changes in 1.1.0. The measurements' form is agreed (Sandesh #3529, #3532):
a name, a number, a unit, what it was measured at (commit, run or release), on a CR or a release, and an optional
short label, shown and never counted, such as Q3's file. Model B posts counts, not ratios: `complex-functions` and
`functions` (Q1), `duplicated-runs` and `runs` (Q2), `largest-module-lines` and `production-lines` (Q3, labelled with
the file), `test-lines` and `production-lines` (Q4). R4's comparison is the same names on the CR at the merge base
and at the merge. A later value for the same item carries a reason and wins; nothing is deleted. A label holds
nothing that should not be shown to whoever reaches the board. Crucible's retention limits stay as they are
(Q11, Genesis #3523). Data that could not be captured, or has expired, reads unknown, never 0.

### No decision is programmed from them

The architecture document says so of the indices, and it holds. Crucible's note for later has a router that would
choose a model at each start from the indicators (#3414); that would need the user to change the architecture
document. Under Genesis's ruling (#3428, #3442) there is no automatic switching: the dispatcher's routing changes only
through the project's configuration, the orchestrator recommends at the SCRUM with costs, exclusions, quality, rework
and uncertainty, and a switch is the user's ruling. A recommendation needs a chance of success per model and class,
which only a trial can give; on a plan, quota and not dollars decides what can run (#3426).

## The class of a change request (R3, on trial for one release)

The first rule mixed two things. Points say how likely rework is; the risk questions say how much harm a mistake would
do. **Effort decides who builds; harm decides how it is checked. Simple means low on both.**

**Effort, from the points** (medians of 108 change requests):

| Points | Product files | Lines added | Build time | Fix commits |
|---|---|---|---|---|
| 2 | 0 | 0 | 0.4 h | 0 |
| 3 | 0 | 0 | 0.9 h | 0 |
| 5 | 3 | 49 | 1.4 h | 1 |
| 8 | 7 | 223 | 2.2 h | 2 |
| 13 | 10 | 481 | 2.5 h | 3.5 |

High effort starts at 8 points: all 22 such change requests had a FIX, against 13 of 17 below.

**Harm: any yes makes it high.**

1. It changes a contract that another module, a user or a project relies on.
2. It can destroy or overwrite a user's files.
3. It touches security, permissions or publishing.
4. More callers than the limit depend on it. The limit is not set yet.
5. It is hard to undo once released.

A tool answers 1 to 4 from the code; the orchestrator answers 5.

| | Low harm | High harm |
|---|---|---|
| **Low effort** (5 points or fewer) | **Simple** (23 past): a short spec; one agent writes the test, then the code; another verifies; the gate | **Complex** (28 past): the contract settled first, AUDIT, the user's approval of the design; one agent builds; VERIFY; the gate |
| **High effort** (8 points or more) | **Complex** (11 past): split it if it divides cleanly; if not, AUDIT, separate RED and GREEN, VERIFY, the gate | **Complex, full process** (48 past): the contract settled first, AUDIT, the user's approval, separate RED and GREEN, VERIFY, the gate |

- **A design question still open?** The change request is not classed yet. The design is settled first.
- **Checked twice:** when the spec is written, and against the real change before the merge. A class only goes up; only
  the user lowers one.
- **Limits:** past harm was judged by which files changed, so "high" is probably overstated. The split has not been
  tried on new work; A3 and B2 will show, over the trial release, whether the line is in the right place.
- **AUDIT on complex change requests only** overrides rule of building 9, which audits every spec. The rationale: the
  cost of a check should follow the risk. A3 and B2 will show whether quality suffers.
- A chore stays as the dictionary defines it: one agent or the orchestrator, then a review.

## Proposed: what design must produce

A better specification is a more exact one, not a longer one. Before a complex change request, or a wave of them, is
built, the design holds:

1. **The words:** each new domain word in the project's dictionary (rule of specification 1, the ubiquitous language).
2. **The boundaries:** which module, in the sense of a bounded context, each change request belongs to.
3. **The contracts between modules,** settled first. Agents can build either side in parallel once they are fixed.
4. **The acceptance criteria,** each one checkable.
5. **The carrier of each rule:** tool or description.
6. **The class and its points.**

## Tool or description (R6)

| The rule | Its carrier |
|---|---|
| A program can decide it from data: an order of steps, a format, a required field, a limit | A tool or a hook, which refuses or does it |
| It needs judgement: intent, trade-offs, whether a design fits a goal | A skill or an agent definition |
| Both | The tool enforces its part. The description covers only the judgement, and names the tool |

A rule carried by a tool is not repeated in prose. The map, accepted; none of these commands exists yet, and each is
its own change request, filed after the hold:

| Work | Carrier | What the tool does | What stays written |
|---|---|---|---|
| Compute the KPIs | Tool | Reads Crucible's records through its client, and returns every indicator with its evidence | One line in the SCRUM's steps: run it, then judge |
| Measure code quality | Tool | Q2, Q4, Q3 exactly, and the comparison with the last release on the files a change request touched (R4), one adapter per language | None |
| Class a change request | Both | Checks paths, callers and points, proposes the class, checks again before the merge | `cr-authoring`: how to answer the questions that need judgement |
| File a change request on the board | Tool | Plan, dependencies, wave order, then the order check | Removed from `cr-authoring` |
| Bootstrap and shutdown | Tool | One command each; the steps run in a fixed order | Each skill shrinks to when to run it and what to report |
| Close out a change request | Tool | Gate, coverage check, status, board; it stops for the user's sign-off | Removed from `orchestration-common` |
| Design a feature: words, boundaries, contracts | Description | None: it is judgement | `gap-analysis`, rewritten around what design must produce |
| Review a change | Description | The tool hands the reviewer the indicators' changes | The VERIFY definition: what to judge |
| Decide who decides | Both | The tool refuses a merge without the user's sign-off | One escalation table, still to be drafted |

**The KPI tool shrinks** from the page's first form, which read git, the board and the session logs itself: Crucible
supplies every indicator but Q2 and Q4 (Q3 only near), so Model B's own measuring is those and the touched-files
comparison, and the rest is read from Crucible.

## Still open

1. **The escalation table,** from the 873 questions.
2. **The orchestrator's usage reader:** its checks for each harness, and who builds it (stage two).
3. **The caller limit** for harm question 4.
4. **Release scope** for the requests to Crucible: which release holds which, and their points. The user's.

## Proposed wording for the architecture document

Not yet in force: the user changes the architecture document himself.

- **Goal 3, or a new principle:** "Effort goes into design. A specification is exact, not long: its words, boundaries and
  contracts are settled before agents build in parallel."
- **Indices:** the fourteen indicators of version 1 (R1) replace the present table's rows for quality and efficiency,
  and the sentence that no decision is programmed from them stays.
- **Points:** "Points measure the level of effort. With the risk questions, they decide a change request's class: effort decides who builds, harm how it is checked."
- **Rule of building, new:** "Design names the carrier of every rule: a tool where a program can decide it, a description
  where it needs judgement, and never both for the same thing."
- **Dictionary, new words:** simple change request, complex change request, carrier, design effort.
