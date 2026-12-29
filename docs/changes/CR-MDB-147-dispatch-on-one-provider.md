# CR-MDB-147 — Dispatch on one provider: start lean, confined, the turn confirmed, role and brief in the first prompt

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-20 at the SCRUM, restructuring plan step 12). The
gap analysis writes the spec when this change request is taken up.
**Goal:** 6 (the harness that suits the project)
**Type:** feat (modelb-axi dispatch)
**Points:** 13, the plan's estimate; sized again at the gap analysis.
**Depends on:** CR-MDB-144, CR-MDB-146 (board-authoritative: read `queue`)
**Labels:** dispatcher

## Gap analysis

**Analysed:** 2026-12-29, develop at 56e563e. **Goal:** 6, first stage (a change request's role agents run on a
vendor's own program). **G3 and G4 ruled by Mainline - Genesis, the
user's delegate for design (Sandesh #3553). G1 ruled by the user: (a) (Q15, Sandesh #3567). On G2 (Q16) the user
has set the baseline (Sandesh #3577): Model B stays on Pi with Anthropic, the existing Pi setup is the baseline, and
Model B owns the dispatcher and its pilot validation. Codex is not selected for the pilot, and no model is mandated for
every dispatched child. Codex with an OpenAI model is for the separate Genesis Runtime project.**

**G1, as ruled by the user.** The dispatcher owns and supervises the agent's program, run in its non-interactive mode
as its child. Where `herdr` is installed it is a read-only display. This overrides ruling 4 of the dispatcher note for
delegated workflow agents only; how a Mainline and its Tracks are started is unchanged.

**As ruled (G3, G4).**

- **Breaches (G3(a), within decision 12):** two counts kept apart: writes observed outside the root, and commands
  that would have broken a rule a hook enforces. What could not be observed reads unknown. The permission controls and
  hooks stay as they are. No prompt and no command's payload is kept in telemetry.
- **An unconfirmed start (G4(a)):** at 60 s with no verified acceptance of the turn (a program's start-up metadata
  is not enough), the dispatcher asks only the child it owns to stop, verifies that it exited, and records the
  time-out. Where the outcome is uncertain it stays uncertain: no absence of side effects is inferred. No automatic
  retry. Ending the process is kept distinct from Crucible's provisional *abandoned* after silence, and an uncertain
  report follows the contract's §6.
- **The prompt** goes in by a protected input the program supports (standard input, or a file), never in the
  process's arguments, where any user of the machine could read it.
- **For CR-MDB-150:** only the duplicate session reporting is removed from the procedure; the agent's identity and
  the project's chosen test-run writer are kept.

**Genesis's advice on G1 and G2, for the user:** a supervised child with `herdr` as an observer, and Pi first, for
continuity, provided its confinement and accounting are shown. Ruling 4 stands until the user consents otherwise.

| Entry point | File and symbol | Today | Intended |
|---|---|---|---|
| `modelb-axi dispatch` | none (`modelb_axi/cli.py` has no such verb) | Role agents start only as Pi sub-agents inside the orchestrator's session | One process per agent: reads the role's routing entry (CR-MDB-146), starts the vendor's program lean and confined in the change request's root, confirms the turn, hands the role and the brief in the first prompt, follows the agent to its end |
| The role text | CR-MDB-144's five role sources | Pi definitions | The first prompt carries the role's source and the brief |
| The sub-agent procedure | `skills-src/model-b/references/sub-agent-procedure.md` | The agent registers with Crucible first and unregisters last | Unchanged here. With a dispatcher, `session-start` makes the agent known and `register` is not needed (contract §5); the procedure's text changes with the skills, in CR-MDB-150 |
| The hooks | `hooks-src/scripts/block-direct-*-test`, `block-write-outside-worktree`, `block-raw-git-flow`, … compiled into Pi's extensions | Enforce in a Pi session only | In another vendor's session: the brief states the rule, the dispatcher confines, breaches are counted (decision 12; G3) |
| `herdr` | `herdr` 0.9.5 on this machine | — | Ruling 4 of the dispatcher note: it opens the terminal the agent runs in, where the machine has it (G1) |

**Measured** (2026-12-29, each program's own `--help`; Claude Code 2.1.358, Codex 0.180.0, Pi 1.12.0, agy 1.6.5):

- **Every one has a non-interactive mode with structured output** (`claude -p --output-format stream-json`,
  `codex exec --json`, `pi -p --mode json`, `agy -p --output-format stream-json`) and sets the model and the effort by
  flag (`--model`, and `--effort` or `--thinking`).
- **Starting lean on a plan:** Claude Code's `--bare`, its leanest start, reads no OAuth login, only an API key, so
  it cannot be used on the user's plan; a lean start there is `--setting-sources project` with `--strict-mcp-config`.
  Pi has `--agent-dir`; Codex layers profiles on its user configuration. How each keeps the user's personal settings
  and tool servers out, while keeping the login, is measured per program at the build.
- **Confinement:** Codex `--sandbox workspace-write` with `--cd`; agy `--sandbox`; Claude Code by permission mode and
  settings; Pi has no sandbox. The trial's escape (a shell run through the user's own tool server) is closed by
  starting lean, since that server is then not loaded.
- **The lost prompt** of the trial came from typing into an interactive terminal the instant it said ready. In the
  non-interactive modes the prompt is an argument or standard input and the first event of the stream confirms the
  turn.

**Kept:** the dispatcher note's rulings 1–8 and its Open points; decision 12; override O7 (`dispatch` may run in
Model B's tree); the contract with Crucible (one writer per session, the launcher; test runs by the agent's own
client); CR-MDB-146's ruling (refuse with no routing; rule 8 checked again at each start).
**Overrides:** Override / Rationale: ruling 4 of the dispatcher note, for delegated workflow agents only: `herdr`
shows the agent's output and does not own its process / the dispatcher must see the agent's stream and its end to
report and stop it, and a typed prompt can be lost. Consented by the user (Q15, Sandesh #3567).
**In scope:** one provider; the start, the confinement, the turn's confirmation, the first prompt, the exit; the
record of what it started. **Out of scope:** a second provider (CR-MDB-148); spend, caps and session reports
(CR-MDB-149); the skills' dispatch (CR-MDB-150); orchestrators through the dispatcher (stage two).
**Points:** 13.

**The choices as they were put (Sandesh #3552):**

- **G1, how the agent runs.** (a, recommended) The dispatcher runs the vendor's program in its non-interactive mode as
  its own child: it reads the structured stream, sees the exit, and so can report and end the session itself (the
  contract's open point D4 closes). Where `herdr` is installed it opens a pane that shows the agent's output as it
  comes, read-only. (b) The agent runs interactively in a `herdr` terminal, as ruling 4 reads literally: the user can
  type to it, but the dispatcher is not its parent, so following it, its tokens and its end need `herdr`'s own
  reporting, and the lost-prompt risk returns.
- **G2, the first provider.** (a) Claude Code: a first-party program on the user's plan; the trials measured its
  structured tokens and its list-price cost. (b) Pi: today's role agents already run on it, so only the dispatch path
  changes, and its session logs are proven; it is the harness Model B was built on, and ruling 3 makes it one vendor
  among the others. No recommendation: it turns on which plan the user wants the role agents to draw on first.
  (c) Codex with an OpenAI model (added at the user's request, Sandesh #3573): the trials measured it building a
  change and reviewing another read-only. It reports tokens as a running total and no cost. Its billing is either the
  user's ChatGPT plan (sign-in) or pay-per-token with an API key (`codex login --with-api-key`); the harness, the model
  and the billing are three separate choices. Nothing blocks it as the first program beyond the budget ruling (Q17)
  and rule 8, which then puts VERIFY and AUDIT on a model other than its own.
- **G3, counting breaches.** (a, recommended) After the agent ends, the dispatcher counts a write outside the root
  (from git's view of both trees) and each command in the agent's stream that a hook would have blocked (a direct
  test runner, raw `git flow`), and records the count; it blocks nothing in stage one. (b) Count only writes outside
  the root.
- **G4, an unconfirmed start.** (a, recommended) No first event within a stated time (60 s) ends the agent, reports
  it *abandoned*, and is never retried by the dispatcher; the orchestrator decides. (b) One automatic retry.

## The need

- **Who has it:** every orchestrator that starts a role agent, and the user, whose accounts and quotas pay for them.
- **What happens today:** role agents start only as Pi sub-agents, inside the orchestrator's own harness. Reaching
  another vendor's models through a third-party plugin got the user's account banned; a vendor's own program, on the
  user's login, is first-party use.
- **Evidence (the trials of 2026-12-19, `docs/research/DN-dispatcher-and-routing.md`):**
  - the same one-word reply cost 193,485 tokens of context with the user's personal settings and tool servers, and
    3,144 with only the project's;
  - a vendor's sandbox did not confine its shell, which ran through a tool server from the user's own configuration;
  - a prompt sent the instant an agent reported ready was lost, though the launcher reported success.

## For the gap analysis

- `modelb-axi dispatch`: one short-lived process per dispatch, never a service; override O7 lets it run in Model B's
  own tree.
- It sets the model and effort, starts the vendor's program lean and confined to the project root (or the change
  request's worktree), uses `herdr` where the machine has it, confirms a turn started, and hands the role and the
  brief in the first prompt.
- Decision 12: in stage one the brief states a rule a hook enforces today, the dispatcher confines the agent, and
  breaches are counted.
- One provider in this change request; more come with CR-MDB-148.
