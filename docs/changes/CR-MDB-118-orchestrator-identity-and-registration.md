# CR-MDB-118 — The orchestrator's identity and registration: one environment variable, registered from bootstrap to shutdown

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-06 by the user's rulings on Crucible's #1839
§1, §2, §4, §5 and §8, the workflow clarifications sent with Crucible 0.5.0). Gap analysis and the spec happen in
order when this CR starts. Pre-review: due (it changes the project registry's schema, what `init` and `migrate`
write, and the orchestrator's procedure, and the user's rulings were needed).
**Type:** workflow (the registry schema, `init`, `migrate`, skills, orchestration rules, the generated agents)
**Priority:** P1 — release 1.0.0, wave 2, after CR-MDB-108 and before CR-MDB-109 (user 2026-12-06;
board-authoritative: read `queue`).
**Depends on:** CR-MDB-108 (the 0.5.0 texts it builds on). Off the board: Crucible 0.5.0 installed locally
(CR-CRU-294: an orchestrator is never pruned, and a finished cycle frees its bindings).
**Labels:** workflow, orchestration, registry, scaffold, crucible, bootstrap, shutdown
**Points:** 5 (user, 2026-12-06).
**Design reference:** PRD-model-b-rationalization D6 (amended 2026-12-06); Crucible #1839 §1, §2, §4, §5, §8;
CR-MDB-074 (its services skill uses the variable).

## Context

Model B's dotenv mechanism (`.envrc` holding `dotenv`, loaded by direnv) exports a project's `.env` into every
shell, so an orchestrator has its identity at every step as an environment variable. Crucible's orchestrator ran
several CRs under a carried name instead, and filed their board records under the wrong id, because the shipped
texts disagree on the key: the `bootstrap` and `shutdown` skills and the registry schema call it
`ORCHESTRATOR_LABEL`, taken from `.env` or `AGENTS.md`, while Crucible's `.env` exports `WORKFLOW_ORCHESTRATOR`.
The `bootstrap` skill's Step 1 also says orchestrators "register per-gate, not necessarily at bootstrap", and
Model B's close-out unregisters and registers again to clear the gate's cycle binding, which Crucible 0.5.0 no
longer needs.

## Scope (seed)

1. **One key, `WORKFLOW_ORCHESTRATOR`** (user, 2026-12-06), replaces `ORCHESTRATOR_LABEL` everywhere: the
   registry schema (`modelb_axi/project_schema.toml`), the `.env` that `init` writes, `migrate` for a project
   that carries the old key, and the skills that name it (`bootstrap`, `shutdown`, `model-b` and its
   references). The orchestrator uses `"$WORKFLOW_ORCHESTRATOR"` in every client and Sandesh call and never
   assumes or carries a name (#1839 §1).
2. **Registered from bootstrap to shutdown** (#1839 §2, §8): every orchestrator (Mainline, a Track, Solo)
   registers at bootstrap and stays registered until shutdown unregisters it; no re-registering before verbs,
   and no unregister and register around a gate or a cycle transition. `bootstrap`'s Step 1 note is reversed. A
   board that drops a live orchestrator is a fault reported to the user, never worked around by registering
   again quietly.
3. **The close-out drops its unregister and register** (#1839 §8; Crucible 0.5.0's CR-CRU-294): after the
   gate's `cycle-done`, `cr-close` needs no re-registration. `orchestration-common`'s close-out and Model B's
   `AGENTS.md` follow.
4. **Agents register bound to their cycle before they run** (#1839 §4) and unregister when done; a client's
   implicit registration on a first heartbeat is a fallback, not a workflow path. The sub-agent procedure and
   the generated definitions state it where they do not already.
5. **The generated services skill** (CR-MDB-074, #1839 §5) registers and removes the orchestrator with the
   variable; CR-MDB-074's seed carries the note, and this CR provides the key it names.
6. **The guards move with the text,** each named at gap analysis; the generated definitions are re-rendered.

## To measure at gap analysis

- Every reader and writer of `ORCHESTRATOR_LABEL` (the schema, `scaffold.py`, `migrate`, the skills, the guards),
  and how `migrate` renames the key in a governed project's `.env` without losing a value.
- A Track's own id (`track<N>-<PROJECT_TOKEN>`): whether it, too, comes from a variable.
- Model B's own `.env` and `AGENTS.md`, and the umbrella repository's (a root session's change, outside this
  repository).
- The behaviour units; whether item 1 splits from items 2–4.
