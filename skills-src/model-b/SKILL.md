---
name: model-b
description: Model B workflow model — the canonical home. Load for orchestration roles (mainline/track/solo), waves, the CR queue (held on the Crucible board), cycle plans, and the universal sub-agent procedure. Use for model b, orchestration, mainline, track, solo, wave, CR queue, sub-agent procedure.
---

# Model B

Model B is a workflow in which a person directs AI agents to build software by test-driven development with
independent review, so that every change serves the goals of the system as a whole.

Every project that uses it keeps two documents at its root, and they bind every role above any skill:

- **`docs/architecture.md`:** the purpose, the goals, the rules of specification and building, the principles and
  the parts. It changes only by the user's ruling.
- **`docs/dictionary.md`:** the project's words, one meaning each. When a word is unclear, the dictionary decides.

A project that lacks either is told to the user at bootstrap.

## Roles

| Role | Scope | Does |
|---|---|---|
| Mainline | the whole project | designs with the user at the SCRUM, files and orders the queue, assigns change requests, carries approvals to the user |
| Solo | the whole project, alone | Mainline's work, and runs the cycles itself |
| Track | one lane, in multi mode | carries out the change requests Mainline assigns, in a worktree each |
| AUDIT | one spec, before it is built | reads the spec against the goals and scope; challenges, never writes a criterion |
| RED, GREEN, VERIFY, FIX | one cycle | write the failing tests; make them pass; review against the criteria; repair what VERIFY found unmet |
| Chore agent | one chore on `develop` | a RED or VERIFY agent under a chore brief, id `chore-<YYYYMMDD>-<slug>-<ROLE>` |

The orchestrator's id is `$WORKFLOW_ORCHESTRATOR`: the root `.env`'s value for Solo and Mainline, and
`track<N>-<PROJECT_TOKEN>` for a Track, set at its launch. A role agent's id is
`CR-<ACRONYM>-NNN-<cycle id>-<ROLE>`; its role is declared at registration with `--role`, never read from the id.

## The chain

```text
Project → Mainline → [Track 1..N] → change request → cycle → runs
```

The board (Crucible) tracks the actors and their actions without being one. It holds the queue, plans, cycles,
runs, milestones and releases: the one record of the state of the work. A Solo project and a five-Track project are
the same model with different actors present.

## The project's registry

`modelb-axi init` writes the project's `.env` at its root from Model B's project-settings schema: its name, token and
acronym, `ORCHESTRATION_MODE` (`solo` or `multi:<N>`), `WORKFLOW_ORCHESTRATOR`, `PROJECT_STACKS`, `RELEASE_TARGETS`,
`CRUCIBLE_PROJECT_KEY`, `SANDESH_PROJECT`, `KNOWLEDGE_CATEGORY` and the rest; `modelb-axi migrate` adds what is
missing. Every tool and role reads the registry from there and never derives it again. `.env.local` holds local
values and no registry key. In a monorepo each sub-project keeps its own `.env`.

## Where each rule lives

| Read | When |
|---|---|
| `references/orchestration-common.md` | every orchestrator |
| `references/orchestration-mainline.md` | Mainline and Solo |
| `references/orchestration-track.md` | a Track |
| `references/sandesh.md` | messages between Mainline and Tracks |
| `references/sub-agent-procedure.md` | every dispatched agent |
| `gap-analysis`, `cr-authoring` | the SCRUM |
| `git-workflow` | branches, commits and releases |
| `crucible` | who runs which client command, and when |
| `bootstrap`, `shutdown` | the start and end of a session |

## Operating rules, every role

- **Do exactly what is asked,** completely, and leave no duplicate or legacy behind.
- **Confirm a destructive operation** before running it; super-user operations are the user's.
- **Another project's working tree is never read without the user's permission;** its messages, published packages
  and installed tools are the channel.
- **Report in plain words.** A failure is stated as one. The board's state is not restated.
- **A user-visible process is never killed;** say what and why, and let the user do it.
- **Edit with the harness's file-edit tool,** never `sed`.
- **Prefer the project's cached reads and compressed shell** where its `AGENTS.md` names them; an AXI command runs
  uncompressed, in the shell's raw mode, and its envelope is read whole.
