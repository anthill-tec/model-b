# CR-MDB-124 — Every agent cleans up its temporary files

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-12 by the user's ruling; PRD D6, amended
2026-12-12). Gap analysis and the spec happen in order when this CR starts.
**Type:** feature (a rule in the rendered agent material)
**Priority:** P1 — release 1.0.0, wave 2, after CR-MDB-122 (board-authoritative: read `queue`).
**Depends on:** none.
**Labels:** agent-rules, generator, init
**Points:** 3 (orchestrator's filing estimate; the gap analysis re-measures it).
**Design reference:** PRD D6 (amended 2026-12-12); CR-MDB-119 §S4 (how the tool-learning rule reached every agent).

## Context

The orchestrator parked scratch in `~/.cache` and left finished CRs' scratch behind; the user ruled that cleaning up
is every agent's job: "If you put temporary generated files in a folder other than /tmp it is your job to ensure it
is cleaned out after its purpose is met", and, for a file a sub-agent leaves for the orchestrator, "it is the
orchestrator's job to clean up the files once it is consumed. Of course this excludes /tmp." No shipped rule says so. The goal is that no throwaway temporary files are left to bloat the user's filesystem.

## Scope (seed)

1. **The rule, identical everywhere:** "Scratch files go under `/tmp`. A temporary file or folder created anywhere
   else is removed by whoever created it as soon as its purpose is met; one a sub-agent creates to pass its findings
   to the orchestrator is removed by the orchestrator once it has read it." `/tmp` is exempt from both (the user's
   addition, 2026-12-12). The gap analysis settles the final wording with the user.
2. **Where it goes** (as CR-MDB-119 §S4 placed the tool-learning rule): the `AGENTS.md` `init` renders, the five
   generator templates (so all 21 agent definitions), Model B's own `AGENTS.md`, `orchestration-common.md` and
   `sub-agent-procedure.md`.
3. **The briefs:** the orchestration rules' brief requirements name it, so every dispatch carries it.
4. **A test pins the sentence** in the `init` render and the definitions, as CR-MDB-119's AC7 does.

## To measure at gap analysis

- Whether any shipped material tells an agent to write scratch outside `/tmp` (a cache, the project tree), and what
  it should say instead.
- Whether a close-out or gate step leaves files the rule then forbids.
