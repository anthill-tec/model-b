# CR-MDB-148 — Providers as configuration: a second vendor's program, and Pi with a local model

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-20 at the SCRUM, restructuring plan step 13). The
gap analysis writes the spec when this change request is taken up.
**Goal:** 6 (the harness that suits the project)
**Type:** feat (dispatcher providers)
**Points:** 8, the plan's estimate; sized again at the gap analysis.
**Depends on:** CR-MDB-147 (board-authoritative: read `queue`)
**Labels:** dispatcher, providers

## Gap analysis

**Analysed:** 2026-12-29, develop at ae3fea6. **Goal:** 6 (the harness that suits the project; its reasons 1, 3, 4
and 5). **Choices G1 to G3 are with Mainline - Genesis, the user's delegate for design (Sandesh #3554).**

| Entry point | File and symbol | Today | Intended |
|---|---|---|---|
| A provider definition | none | After CR-MDB-147 the dispatcher drives one program | Data, not code: how the program starts, and how its tokens, cost and quota are read (G1) |
| The routing configuration | CR-MDB-146 | A role names a harness, model, effort and budget | Unchanged; a harness names its definition |
| Rule 8 with two providers | CR-MDB-146's check at each start | Another model | Another provider's model for VERIFY and AUDIT where two are configured |
| The dispatcher's stream reader | CR-MDB-147 | Reads one program's stream | Reads any program a definition describes |

**Measured** (2026-12-29, each program's `--help`):

- The four programs differ in every part a definition must hold: the non-interactive flag and output format
  (`-p --output-format stream-json`, `exec --json`, `-p --mode json`), the model and effort flags (`--effort`,
  `--thinking`, a `:<thinking>` suffix on Pi's model), the lean start and the sandbox (see CR-MDB-147's page).
- **Tokens:** Claude Code per message, where one message can fill several rows of its stream and is counted once by
  its id (Crucible #3490); Codex a running total, no cost; Pi tokens and cost per message.
- **Quota:** agy (Antigravity) has `agy usage --json`, "Show account quota usage", so its plan's quota can be
  reported (contract §4.12). Claude Code and Codex show it only on their interactive screens.
- **Pi with a local model** reports tokens; a local model has no bill, so its cost is left out (unknown), never sent as
  0, and its billing reads *local*. Not yet run here.

**Kept:** the dispatcher note's rulings 1 (one provider per harness), 6 (local models through Pi) and 7 (a provider is
a definition; a new one needs no new code); rule 8; the contract (running totals, unknown never 0, billed and notional
never added together).
**Overrides:** none under G1(a). G1(b) would override ruling 7 and needs the user's consent.
**In scope:** the definition's form; definitions for the second program (G3) and for Pi with a local model; rule 8
across providers; quota where a program reports it. **Out of scope:** spend reports and caps (CR-MDB-149); any usage
interface over the network.
**Points:** 8.

**Choices for Genesis (Sandesh #3554):**

- **G1, the definition's form.** (a, recommended) Declarative: the start as a template of arguments; the stream as a
  mapping (which events carry usage, the field of each token kind, running total or per turn, the key that makes a
  message count once); the cost field and its basis; the quota command and its fields. A program that cannot be
  described this way stops at its gap analysis. (b) A small adapter in code per program: sturdier against a format's
  quirks, but each new provider is code, against ruling 7.
- **G2, where definitions live.** (a, recommended) Model B ships one for each program it has measured, in the wheel;
  a definition of the same name under `MODELB_HOME` replaces it on that machine, so a user corrects or adds one without
  a release. (b) Only under `MODELB_HOME`, written by `init`'s questions.
- **G3, the second program.** Turns on CR-MDB-147's G2. With Claude Code first: (a, recommended) Codex, measured in the
  trials building a change and reviewing another read-only, so VERIFY and AUDIT can run on another provider at once;
  (b) agy, whose quota is reportable but which no trial has run.
  With Pi first, as Genesis advises the user for CR-MDB-147 (Sandesh #3553): the second program is a vendor's own,
  on another provider from the model Pi runs, so that VERIFY and AUDIT can move to it: Codex, trial-measured as a
  reviewer, or Claude Code, if Pi's role agents run another provider's models.

## The need

- **Who has it:** the user, who wants a role on another vendor's model or a local one, for capability, price or the
  quota of another plan.
- **What happens today:** after CR-MDB-147 the dispatcher drives one provider. A second needs code.
- **Evidence:** goal 6 and its five reasons; `docs/research/DN-dispatcher-and-routing.md` § Routing 6–7 (local
  models through Pi; a provider is a definition the dispatcher reads); the trials, where Codex built a change and
  reviewed another read-only from a brief.

## For the gap analysis

- A provider definition says how its program is started and how its tokens and quota are measured.
- Not yet measured (the note's list): the Antigravity program, Pi with a local model, any provider's usage interface.
- Rule of building 8 with two providers: VERIFY and AUDIT on the other provider's model.
