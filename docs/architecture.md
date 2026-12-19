# Model B — Architecture

**Status:** AFFIRMED by the user, 2026-12-19. It changes only by the user's ruling.

The words used here are defined in [the dictionary](dictionary.md).

## Purpose

Model B is a workflow in which a person directs AI agents to build software by test-driven development with
independent review, so that every change serves the goals of the system as a whole.

## Goals

The primary goal, as the user stated it:

> Effective TDD, and goal-oriented specs that meet the goals of the system as a whole.

It holds when these six are true of every project that uses Model B, Model B itself included.

| # | Goal | How we know |
|---|---|---|
| 1 | **Test first, reviewed independently.** Every change to what a project ships starts from a failing test, and is reviewed by an agent that wrote none of it. | Each merged change request has a RED run that failed, a GREEN run that passed, and a VERIFY. |
| 2 | **Every spec serves a goal.** A change request names the goal it serves. Its spec states what must be true and how to check it, in the project's dictionary words, and says nothing of how to build it. | Read at the gap analysis, and again at VERIFY. |
| 3 | **The thinking is done before the building.** A change request merges with its spec as it stood when its branch was cut, and without a FIX cycle. | The share of change requests with a FIX cycle, and with a spec edit after the branch was cut. |
| 4 | **Tests in proportion.** Every test protects behaviour someone relies on. None checks text, layout or counts. | Test functions per acceptance criterion, and the share of tests that run the system. |
| 5 | **Light to carry.** An orchestrator can start a change request having read little, because each rule is written once and no tool is explained twice. | The lines an orchestrator must read before a change request's first cycle. |
| 6 | **The harness that suits the project.** A project can be started on a harness other than the one Model B was built on, chosen for what its models can do and for the subscription plans the user holds. | In two stages. First, a change request's role agents run on each supported vendor's own program. Then, an orchestrator takes a change request from start to merge on each supported harness. |

Goal 6 is a strategy, in the user's words: many providers' accounts and subscriptions, used flexibly. It lets the
user:

1. be tied to no single provider;
2. take up newer model capabilities as they appear;
3. benefit from the price competition between providers;
4. choose a model by role or by effort;
5. use the economical quotas of several providers' subscriptions.

Where Model B itself starts, from the review of 19 December 2026. No targets are set: see Indices.

| Goal | Starting point |
|---|---|
| 3 | 28 of 83 completed change requests name a FIX cycle, and 14 of the latest 17. The spec was edited after the branch was cut in 58%. |
| 4 | The latest change request added 61 test functions for 8 criteria. About 40% of the suite's test methods never run the system. |
| 5 | About 2,785 lines. |
| 6 | One harness. Reaching one vendor's models through a third-party plugin got the user's account banned. |

## Indices

Ruled by the user on 19 December 2026. Four kinds of index are read together.

| Kind | Index |
|---|---|
| Quantity | The acceptance criteria delivered: those VERIFY found met. |
| Quality | First-pass yield: change requests merged with no FIX cycle and no spec edit after the branch was cut. Repair rate: change requests that later needed another to correct them. |
| Efficiency | Tokens per accepted criterion, split into building, checking and rework. The rulings asked of the user per change request. |
| Value | The movement of each goal's measure, and how the work divides between the goals and repair. |

- They support a judgement, chiefly about routing. They are never a score to reach, and never a target handed to an
  agent.
- They are read by the user and the orchestrator at the SCRUM, at the edge of a wave or after a release. No decision
  is programmed from them.
- Points size a change request and decide when it is split. They do not measure value.

## Rules of specification

These are the user's rules for how any project that uses Model B is specified.

1. **One language.** The project keeps a dictionary: the most precise and the simplest words it can find, one meaning
   each, written for the user to read. When a word is unclear, the dictionary decides. (After Eric Evans,
   *Domain-Driven Design*.)
2. **The goals are the measure.** They are agreed at the start of the project, and the project lives or dies by them.
3. **Look back at the goals.** Whenever a spec evolves or a new feature is asked for, ask whether it moves away from
   the goals. If it might, tell the user, even when it is only an estimate.
4. **Intent and scope match.** Design makes sure that the scope to be built is what the user intends. That is the work
   of the gap analysis, done at the SCRUM between change requests.
5. **Scope may change; the goals are consulted.** Every design change is read against this document. Scope that goes
   beyond the goals is re-affirmed and approved by the user, who is given the context and the downstream impact.
6. **The orchestrator keeps these rules** whenever it designs with the user.

## Principles

- **Features are locked.** A feature changes only for a stated need, as a named override the user consents to.
- **A spec says what, not how.** It states the functionality expected and criteria that can be checked.
- **The gap analysis closes a triangle** before anything is built: the feature as the user intends it, the code as it
  stands, and the architecture.
- **FIX cycles and spec edits during a change request are exceptions.** Each is a sign that the gap analysis missed
  something.
- **Tests test features, never guard.**
- **Review is independent.** The agent that verifies a change wrote none of it and changes nothing.
- **Tools keep their own intent.** Model B uses each tool for what it is for. It does not repeat what a tool
  documents, keep a second copy of what a tool holds, or override what a tool decides.
- **Each rule is written once.**
- **Model B follows what it ships.**
- **It lives in the project root.**

## Rules of building

Ruled by the user on 19 December 2026.

1. **The gap analysis is a fast task of the SCRUM, written as a skill.** It is done in the interval before a change
   request is taken up. It re-examines the feature against the user's intent and the goals, and may propose a change
   of scope. The user approves anything beyond the goals.
2. **Neither the spec nor the brief holds implementation detail.** With the spec written by the rules above, RED
   chooses the detail from the criteria and the code, and reports its choices. Its tests are the contract. If RED has
   to stop and ask, the question is settled within the cycle.
3. **Prose is never tested.** Skills, agent definitions, documents and specs are natural language, and testing them
   as if they were code is foolish. Their wording is agreed and frozen at the gap analysis, and reviewed. Only the
   code that generates or deploys them is tested. A change to prose alone is design-time work, done as a chore is. It
   becomes a change request, with tests, only when the code that generates the prose changes.
4. **What a program consumes is asserted exactly; what a person reads is not.** Files written, exit codes, keys and
   envelope fields are asserted exactly. Text for a person is tested for the fact it must carry, never for its
   wording.
5. **A test has to earn its place.**

   | Tier | Written when |
   |---|---|
   | Unit | A piece of logic has a decision in it that a test at the boundary cannot reach cheaply: a parser, a predicate, a calculation. One table-driven test per rule. |
   | Integration | Two parts meet: a command's entry point, an installer writing into a sandbox, a hook run by its harness. This is the default: one test per criterion, through the public entry point, asserting the outcome. |
   | End to end | A user's journey would cost data or a release if it failed. One per journey. |

   RED may decline a test and say why. VERIFY may report a surplus test. FIX may delete one.
6. **A FIX cycle opens only when VERIFY finds a criterion unmet, a failing test of the feature, or a broken standing
   rule.** Anything else VERIFY notices goes on a list the orchestrator files or drops. The user is not asked item by
   item.
7. **Model B does not explain its tools.** A skill names the tool and the task, and the tool's own help is the
   reference. A skill adds context only where that help does not give enough.
8. **An adversarial role runs on another LLM.** VERIFY and AUDIT each use a different LLM from the work they
   check: another provider's model where the project has two providers, otherwise a different model from the same
   provider, and then the stronger of the two. RED and GREEN may share one. A change request's VERIFY is scoped to its
   criteria, so it does not need the most advanced model at the highest effort.
9. **Every spec is audited before it is built.** After the gap analysis has edited the spec, the AUDIT agent takes
   it apart against the project's goals and scope: the features it defines and its acceptance criteria. AUDIT is a
   business stakeholder, not a technical reviewer: its job is to catch a spec that is not aligned with the larger
   goals. The audit also runs across a release's specs in the design session that opens the release. Its purpose is
   that neither the orchestrator nor the user asks for a feature that is far outside the project's scope, so that
   design decisions are taken with care. AUDIT is a design-phase agent, and never the author of the spec. A spec the
   audit finds outside the goals is brought back within them or dropped. If the user insists, with a rationale for
   widening the project's scope, this document and the foundational design are refactored first. The audit replaces
   the spec pre-review: no other agent reviews a spec before it is built. AUDIT challenges a spec and never adds a
   criterion: an addition goes back to the spec's author.

## Parts

What Model B gives a project:

| Part | What it is for |
|---|---|
| Skills | Instructions for the orchestrator and the agents: how to specify, analyse, build, review and release. |
| Agent definitions | How a harness starts an agent in the role RED, GREEN, VERIFY or FIX, for the project's stacks, or in the role AUDIT. |
| Hooks | Rules the harness enforces, such as running tests only through Crucible. |
| Permission policy | The harness settings that keep an agent's actions inside the project and the workflow. |
| `modelb-axi` | Sets a project up, brings it up to date, and reports whether it is ready to release. |
| Stack material | What each stack needs to build, test and package. |

What Model B relies on and does not own:

| Tool | Its job |
|---|---|
| Crucible | Runs and records tests, and holds the board: the one record of the state of the work. |
| Sandesh | Carries messages between orchestrators. |
| lean-ctx | Compresses what an agent reads. |
| The harness and its extensions | Run the agents and give them their tools, permissions and sub-agents. |

## Using this document

- It is read at every design change (rule 5).
- It changes only by the user's ruling. Each change is dated under History.
- Every project that adopts Model B keeps its own architecture document and its own dictionary.
- The PRD and the design notes under `docs/research/` remain the record of the decisions made so far. This document
  states what those decisions are for. A decision that works against a goal here is raised with the user.

## History

- 2026-12-19: first written, from the user's statements of 13 to 19 December 2026 and the critical review of
  19 December.
- 2026-12-19: the rules of building added, from the user's rulings on that review.
- 2026-12-19: affirmed by the user.
- 2026-12-19: rule of building 8 added by the user's ruling: an adversarial role runs on another LLM.
- 2026-12-19: the indices added by the user's ruling; no targets are set.
- 2026-12-19: rule of building 9 added by the user's ruling: every spec is audited against the goals and scope
  before it is built. Rule 8 completed: with one provider, the adversarial role takes the stronger model.
- 2026-12-19: rules of building 2 and 3 completed by the user's rulings: a question from RED is settled within the
  cycle; a change to prose alone is design-time work, not a change request.
- 2026-12-19: goal 6 added by the user's ruling; it was a principle before. Its measure is staged, by the user's
  ruling of the same day: role agents first, the orchestrator after. Its five reasons added in the user's words (the
  retired Roundhouse project's name removed from the fourth, by the user's ruling).
