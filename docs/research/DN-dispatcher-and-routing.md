# DN — The dispatcher, routing and budgets

**Status:** DRAFT 2026-12-19. This note records the user's rulings of 19 December 2026 and what two small trials
measured. It is not yet a design: the design, and the change requests that build it, come with the restructuring plan.

The words used here are defined in [the dictionary](../dictionary.md). The goals it serves are in
[the architecture document](../architecture.md), chiefly goal 6 and rules of building 8 and 9.

## Why

- Reaching one vendor's models through a third-party plugin got the user's account banned. A vendor's own program, on
  the user's own login, is first-party use and counts against the user's plan.
- Goal 6 and its five reasons: no single provider, newer capabilities, price competition, a model chosen by role or
  by effort, and the quotas of several subscriptions.
- The retired Roundhouse project routed model traffic through a router called Switchyard. That strategy is dropped.
  Routing is done here instead.

## Rulings

### What the dispatcher is

1. Model B builds its own small dispatcher. None of the code of `neural-swarms`, which inspired it, is reused: that
   project has no licence, and its agents coordinate by messaging each other, which Model B's cycles do not do.
2. It is a command in `modelb-axi`. Any orchestrator, on any harness, runs it through its shell. It is a short-lived
   process, one per dispatch, and not a service.
3. Each agent it starts is the vendor's own program, run in the project root, or in the change request's worktree in a
   multi-track project. The harness on which Model B was built becomes one of its vendors, so there is one dispatch
   path.
4. It uses `herdr`, where the machine has it, to open the terminal the agent runs in.
5. The work is staged. Role agents come first: RED, GREEN, VERIFY, FIX and AUDIT. The orchestrator on other harnesses
   comes after. Whether Mainline starts Tracks through the dispatcher is decided after the first stage, with
   measurements; multi-track projects exist and must keep working.
6. This overrides, with the user's consent: the earlier ruling that Model B owning a harness is a non-goal
   (DN-multi-harness-deploy-model §D11); the ruling that a sub-agent inherits its parent's sandbox
   (DN-four-harnesses R8); and the per-harness sub-agent work planned in CR-MDB-131, 134 and 137.

### What the dispatcher must do

1. Set the agent's model and its effort or thinking level.
2. Hand the agent its role and its brief in the first prompt. A role agent is a fresh session of the vendor's program,
   so no per-harness agent-definition file is needed for it.
3. Start the agent lean: with the project's settings, and without the user's personal settings and tool servers.
4. Confine the agent to its folder.
5. Confirm that a turn really started.
6. Read the agent's statuses and events, and count its tokens.
7. Enforce the role's budget.
8. Report to Crucible on the agent's behalf, through Crucible's client and never its web interface. The orchestrator's
   own events take the same path: rulings asked, overrides and routing changes.

### Routing

1. Each harness is tied to one provider. Routing chooses among that provider's models.
2. A configuration in the project holds the routing map, one entry per role: harness, model, effort and budget. The
   dispatcher reads it afresh each time it starts an agent.
3. The first routing is set by a question-and-answer with the user when the project is first set up.
4. Routing adapts through the configuration, never inside the dispatcher. The main orchestrator watches what the
   dispatcher reports, recommends a change, consults the user where required, and writes the change back. The next
   agent started follows it.
   - The orchestrator acts and then reports when it moves a role to another harness or model already allowed, changes
     a role's effort, or makes any change that lowers cost.
   - The orchestrator asks the user first before it adds a harness or a provider, raises any budget, moves AUDIT off
     the most advanced model, or moves RED or GREEN to a weaker model (user ruling 2026-12-19).
5. An adversarial role never runs on the same LLM as the work it checks (rule of building 8). The router refuses a
   change that would break this.
6. Local models stay in scope, through the Pi harness.
7. A provider is a definition the dispatcher reads from configuration: how it is started, and how its tokens and its
   quota are measured. A new provider needs no new code.

### Budgets and telemetry

1. Budgets are in cost and in share of a plan's quota. Tokens are the recorded fact beneath both.
2. A budget is declared at two levels: per role, in the project's configuration, as the cap for one agent's run; and
   per wave, set by the user at the SCRUM that opens it. A change request has none of its own. A budget does not follow
   the model.
3. Crucible keeps the price table and derives cost. Use on a plan shows its quota share and a notional list-price
   cost. Figures are in US dollars, and the dispatcher converts any other currency before reporting.
4. Each tool reports what it does itself. The dispatcher reports agent sessions. Sandesh reports its own messages to
   Crucible, so the dispatcher is not in that path.
5. A session report carries: the provider and model; plan or pay-per-token; the tokens by category, with the context
   loaded at the start of the session separate where known; any cost the harness reports; and the role's cap. The
   exact commands follow Crucible's own design note.
6. Crucible records and shows. It decides nothing and stops no agent.

## What the trials measured

Two trials on 19 December 2026, in a scratch repository, with the programs installed on the user's machine.

| Question | Claude Code | Codex |
|---|---|---|
| Started through `herdr` | About 4 seconds | About 4 seconds |
| Stops to ask | Once, at its workspace trust prompt for a new folder | Never, with its approval setting at "never" |
| Model and effort set by flags | Both | The model; the effort level came from its configuration |
| Built a small change from a brief | Yes, tests first, in 11 seconds; it chose one detail itself and reported it | Yes, tests first, in 25 seconds |
| Reviewed another's change, read-only | Not tried | Yes: each criterion met or not met, then a verdict |
| Tokens as structured output | Yes, in its non-interactive mode, per session and per model | Yes, in its non-interactive mode, per turn |
| Cost | Yes, a list-price cost even on a plan | No |
| Quota share | Only on its interactive screen | Only on its interactive screen |

Three findings shape the design.

- **Start lean.** The same one-word reply cost 193,485 tokens of context when the session loaded the user's personal
  settings and tool servers, and 3,144 when it loaded only the project's: about sixty times less.
- **The sandbox did not confine the shell.** Codex ran its shell commands through a tool server taken from the user's
  own configuration, which runs outside Codex's sandbox.
- **A prompt can be lost.** The first prompt sent the instant an agent reported ready vanished, though the launcher
  reported success.

Not yet measured: the Antigravity program, which its documentation says reports quota with a command of its own; Pi
with a local model; and any provider's usage interface.

## Open

- Whether the dispatcher uses each vendor's interactive program through `herdr`, its non-interactive mode, or both.
- How a rule that a hook enforces today, such as running tests only through Crucible, is enforced in another
  vendor's session.
- Whether the routing configuration is tracked with the project or kept per machine, since plans are personal.
- The shape of Crucible's commands, which follows its design note.
