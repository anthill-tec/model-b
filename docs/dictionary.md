# Model B — Dictionary

**Status:** AFFIRMED by the user, 2026-12-19. It changes only by the user's ruling. It refines
`docs/research/DN-model-b-language.md` (2026-07-15), which stays as it was written.

These are Model B's words. Each has one meaning. When a spec, a skill or a conversation uses one of them unclearly,
this page decides. Every project that adopts Model B keeps a dictionary like it for its own domain.

## The language in one paragraph

A **project** has **goals**, set down in its **architecture document**. A **feature** is something the system does
that serves a goal. A **change request** changes one feature: its **spec** says what must be true, and its
**acceptance criteria** say how to check it. Before any code is written, a **gap analysis** sets the feature beside
the code and the architecture and closes the distance between them, and an **audit** then challenges the spec against
the goals. The **orchestrator** then builds the change in
**cycles**: in **RED** an **agent** writes a test that fails, in **GREEN** another makes it pass, and in **VERIFY** a
third checks the result against the criteria. The **user** approves the merge. Change requests travel in **waves**, a
**release** ships what the waves merged, and the **board** remembers all of it.

## Direction

**Project.** A body of software with its own repository root, its own goals and its own dictionary.

**User.** The person the project is built for and with. The user owns the goals, and approves scope beyond them,
overrides and merges.

**Goal.** An outcome the project must achieve, agreed at its start. A goal says what must be true and never how. The
project succeeds or fails against its goals.

**Architecture document.** The project's founding document: its purpose, goals, principles and parts. It is read
again at every design change.

**Dictionary.** The project's words, one meaning each, written for the user to read. It is the first reference when a
word is unclear.

**Feature.** A behaviour of the system that a user or another program relies on. Every feature serves a goal.

**Scope.** What a piece of work will change and what it will leave alone. Scope may move as the software is built. It
passes beyond the goals only with the user's approval.

**Drift.** Specs or scope moving away from the goals without anyone deciding it. Whoever sees drift says so, even when
it is only an estimate.

**Ruling.** A decision made by the user. It is written once, where the rule it settles lives.

## Specifying

**Change request (CR).** One change to the behaviour of what the project ships, with one spec, sized at 13 points or
fewer. It begins when it is filed and ends when it merges.

**Rationale.** The need a change request answers, with the evidence for it. A change request without one is not filed.

**Spec.** A change request's statement of the functionality expected and its acceptance criteria. It fixes what must
be true and leaves the implementation open.

**Acceptance criterion.** A statement about the system's behaviour that can be checked and found true or false.

**Override.** A change to behaviour that an earlier change request or ruling fixed. It is named as an override, with
its rationale, and needs the user's consent.

**SCRUM.** The design conversation between the user and the orchestrator, held between change requests. What was
built is looked at against the goals, new change requests are filed, and the next one gets its gap analysis.

**Gap analysis.** The check made before a change request is built: a fast task of the SCRUM, done in the interval
before the change request is taken up. It compares three things and aligns the spec with all of them:

```text
                 the feature
           (what the user intends)
              /               \
      the code ——————————— the architecture
   (as it stands)        (goals and decisions)
```

**Audit.** The adversarial check of a spec against the project's goals and scope, made after the gap analysis has
edited the spec and before anything is built. It also runs across a release's specs in the design session that opens
the release. A spec found outside the goals is brought back within them or dropped; if the user insists on widening
the scope, with a rationale, the architecture document is refactored first. It replaces the spec pre-review.

**AUDIT.** The role of the agent that makes the audit. AUDIT is a business stakeholder, not a technical reviewer: it
asks whether a feature and its acceptance criteria serve the project's larger goals, and catches a spec that does
not. It challenges a criterion and never writes one: an addition goes back to the spec's author.

**Points.** The size of a change request on the scale 1, 2, 3, 5, 8, 13. Larger work is split. Points size work;
they do not measure its value.

**Index.** A measure of quantity, quality, efficiency or value, read at the SCRUM to support a judgement. An index is
never a score to reach.

**Brief.** The orchestrator's instructions to an agent for one cycle: the scope and its boundaries, never how to do
the work.

**Contract.** The detail a change settles beneath its acceptance criteria, such as names, formats and ordering. RED
chooses it, and RED's tests state it.

## Building

**Test-driven development (TDD).** Writing a failing test before the code that makes it pass.

**Cycle.** One step in building a change request. There are three kinds: red-green, verify and fix. A cycle ends when
the orchestrator confirms it, never merely because a run passed.

**RED.** The part of a cycle in which an agent writes tests that fail because the behaviour does not exist yet.

**GREEN.** The part of a cycle in which an agent writes the code that makes RED's tests pass.

**VERIFY.** The independent review of the finished change against its acceptance criteria. The reviewing agent wrote
none of the work and changes nothing.

**FIX.** A cycle that corrects what VERIFY found wrong: a criterion unmet, a failing test of the feature, or a broken
standing rule. It is the exception: a change request is meant to merge without one.

**Test.** Code that runs the system and checks a behaviour someone relies on.

**Tier.** The kind of a test, by what it needs in order to run. The tiers and their definitions are Crucible's:

- **unit:** nothing beyond the code under test: no process, no socket, no live service, no wait on the clock;
- **module:** one module or package, across its own boundary;
- **integration:** a real dependency: a spawned process, a socket, a live service or a wait on real time;
- **end to end:** the assembled system, driven the way it is really driven;
- **BDD:** executable specifications, in the project's own form;
- **regression:** every tier the project declares, run as one suite.

**Guard.** A check on text, layout or counts instead of behaviour: that a sentence is present, or that a folder holds
nine files. A guard is not a test, and is not written.

**Prose.** Text written for a person or a model to read: skills, agent definitions, documents and specs. Prose is
reviewed and never tested. Its wording is agreed and frozen at the gap analysis. A change to prose alone is
design-time work, done as a chore is; it needs a change request only when the code that generates it changes.

**System under test.** What the project ships. Tests are written for it and for nothing else.

**Pre-merge gate.** The run of the suite a change request must pass before it merges.

**Wave gate.** The review pipeline run when a wave ends, before a release.

**Merge sign-off.** The user's approval to merge a change request, given on the evidence of its cycles and its gate.

**Chore.** Work done directly on the development branch, without a change request: a fix to something the project
does not ship, such as test plumbing, or a change to prose alone once its wording is agreed.

## Actors

**Actor.** Anyone who acts in the workflow: the user, an orchestrator or an agent.

**Role.** What an actor is there to do, and so what it may do.

**Action.** One thing an actor does that the board records: a run, a step of a plan, a milestone.

**Orchestrator.** The agent session that runs the workflow with the user. It analyses, briefs, checks and reports; the
agents write the code and the tests. An orchestrator is one of three:

- **Mainline:** the one coordinator of a project, and the user's only channel;
- **Track:** a worker that builds its assigned change requests alongside other Tracks, and answers to Mainline;
- **Solo:** a Mainline working alone, with no Tracks.

**Agent.** A worker the orchestrator dispatches for one job: a part of one cycle, in the role RED, GREEN, VERIFY or
FIX, or an audit, in the role AUDIT.

**Adversarial role.** A role whose job is to find what is wrong in another's work: VERIFY, which checks a change
against its criteria, and AUDIT, which checks a spec against the goals. It runs on a different LLM from the work it
checks.

## Tracking

**Board.** Crucible's record of the workflow: the queue, plans, cycles, runs and releases. It is the one place where
the state of the work is kept.

**Queue.** The ordered list of change requests on the board.

**Plan.** The cycles declared for one change request.

**Run.** One execution of tests, recorded on the board against its cycle.

**Milestone.** A recorded moment in the workflow, such as a gap analysis finished or a change request merged.

**Wave.** A group of change requests worked through together. A wave ends at a pause for review.

**Release.** A version of the project shipped to its users. A release is an event at a wave's end, not a change
request.

## Where it runs

**Harness.** The program that runs an AI model as an agent and gives it tools.

**Stack.** What a project is built with: a language and its build, test and packaging tools.

**Skill.** Written instructions an agent loads when it takes up a kind of task.

**Agent definition.** The file that tells a harness how to start an agent in one role.

**Hook.** A script the harness runs at a set moment, which may block the action about to happen.

**Project root.** The top folder of the project's repository. Everything Model B gives a project lives there.

**Tool.** A program Model B relies on and does not own, used for what it is for. Crucible runs and records tests and
holds the board. Sandesh carries messages between orchestrators. lean-ctx compresses what an agent reads.

## Words that must not blur

| The pair | The difference |
|---|---|
| Goal and scope | A goal is fixed at the start and judged at the end. Scope is what one piece of work touches, and it moves. |
| Spec and brief | The spec binds the change request and is approved by the user. The brief instructs one agent for one cycle. |
| Test and guard | A test runs the system. A guard reads the repository. |
| Cycle and run | A cycle is a step of the work. A run is one execution of tests inside it. |
| VERIFY and gate | VERIFY is a review by an agent. A gate is a run of the suite. |
| Wave and release | A wave groups the work. A release ships it. |
| Override and drift | An override is a change the user consented to. Drift is a change nobody decided. |
| Change request and chore | A change request changes how what ships behaves. A chore changes prose, or what does not ship. |
