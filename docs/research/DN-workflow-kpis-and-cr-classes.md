# DN — Performance indicators, change request classes, and what is a tool

**Status:** DRAFT 2026-12-23, from the workflow SCRUM. It records what the user has agreed, what the past work
measured, and what is still proposed. Nothing here binds until the user rules on it.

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

## Proposed: indicators, version 1

They extend the indices in the architecture document.

| # | Indicator | Starting value | Source |
|---|---|---|---|
| K1 | Design effort: active time and cost from the start of the gap analysis to the approved spec | Not measured | Crucible 1.1.0 `orchestrator-event`, `session-spend` |
| K2 | First-pass yield: merged with no FIX and no change to the spec's content after the branch was cut | At most 15% | Board now. `cr-close --late-spec-edits` in 1.1.0 |
| K3 | Repair rate: change requests that later needed another to correct them | Not measured | `cr-plan --corrects` in 1.1.0 |
| K4 | Build time, first branch commit to merge | 1.9 h | Git |
| K5 | Cost per accepted criterion, split into design, building, checking and rework | By points only, above | `session-spend`, `cr-plan --acs` in 1.1.0 |
| K6 | Orchestrator's share of the cost | 60% | Session logs now. `session-spend` in 1.1.0 |
| K7 | Questions per change request, and the share where the user chose the recommendation | 86% chosen | Session logs now. `orchestrator-event` in 1.1.0 |
| K8 | Class accuracy: simple change requests that had to become complex, or had a FIX | New | The class recorded on the board |

K7 is the measure of the escalation rules: a question whose recommendation is nearly always taken is a decision the
orchestrator could make and report.

## Proposed: the class of a change request

The orchestrator fills this in while writing the spec. **A change request is complex when it scores 8 points or more,
or when any answer below is yes.** Otherwise it is simple.

| Question | Measures | Answered by |
|---|---|---|
| Does it change a contract between modules, or one a user or another project relies on? | Harm | Tool, from the declared contracts |
| Can it destroy or overwrite a user's files, or does it touch security, permissions or publishing? | Harm | Tool, from the declared paths |
| Do more callers than the limit depend on what it changes? | Harm | Tool, from the call graph. The limit is still to be set |
| Is it hard to undo once released? | Harm | Orchestrator |
| Does it need a design decision the architecture or a design note has not made? | Likelihood | Orchestrator |

- **Points use the same questions,** with the amount of change expected. They stay the measure of effort.
- **The tool checks again before the merge,** against the real change. A simple change request that has become complex
  is treated as complex from there. Only the user lowers a class.
- **The rule is untested.** By file paths alone, 23 of the 110 past change requests would have been simple. The first
  release that uses it will show, through K8, whether the line is in the right place.

| Class | Design | Building | Checking |
|---|---|---|---|
| Chore | As the dictionary defines it | One agent, or the orchestrator | A review |
| Simple | A short spec | One agent: the failing test first, then the code | VERIFY by another agent, then the gate |
| Complex | A full gap analysis, AUDIT, the user's approval | RED and GREEN by separate agents | VERIFY, then the gate |

## Proposed: what design must produce

A better specification is a more exact one, not a longer one. Before a complex change request, or a wave of them, is
built, the design holds:

1. **The words:** each new domain word in the project's dictionary (rule of specification 1, the ubiquitous language).
2. **The boundaries:** which module, in the sense of a bounded context, each change request belongs to.
3. **The contracts between modules,** settled first. Agents can build either side in parallel once they are fixed.
4. **The acceptance criteria,** each one checkable.
5. **The carrier of each rule:** tool or description.
6. **The class and its points.**

## Proposed: tool or description

| The rule | Its carrier |
|---|---|
| A program can decide it from data: an order of steps, a format, a required field, a limit | A tool or a hook, which refuses or does it |
| It needs judgement: intent, trade-offs, whether a design fits a goal | A skill or an agent definition |
| Both | The tool enforces its part. The description covers only the judgement, and names the tool |

A rule carried by a tool is not repeated in prose. The first candidates are the bootstrap, the shutdown, filing a change
request, classing it, and closing it out: each is a fixed order of steps that an agent walks through today.

## Rulings needed

1. **The indicators,** K1 to K8.
2. **The class rule,** and its line at 8 points.
3. **AUDIT for complex change requests only.** This is an override of rule of building 9, which audits every spec.
   Rationale: the cost of the check should follow the risk.
4. **How far an indicator decides.** The architecture says no decision is programmed from the indices. The class would be
   proposed by a tool from the answers above, not from K1 to K8, which only show whether the line is well placed.
5. **The escalation table.** Still to be drafted, from the 873 questions.

## Proposed wording for the architecture document

- **Goal 3, or a new principle:** "Effort goes into design. A specification is exact, not long: its words, boundaries and
  contracts are settled before agents build in parallel."
- **Indices:** K1 to K8 replace the present table's rows for quality and efficiency.
- **Points:** "Points measure the level of effort. With the risk questions, they decide a change request's class."
- **Rule of building, new:** "Design names the carrier of every rule: a tool where a program can decide it, a description
  where it needs judgement, and never both for the same thing."
- **Dictionary, new words:** simple change request, complex change request, carrier, design effort.
