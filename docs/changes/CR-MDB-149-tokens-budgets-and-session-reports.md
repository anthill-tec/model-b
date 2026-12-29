# CR-MDB-149 — Tokens counted, budgets enforced, sessions reported to Crucible

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-20 at the SCRUM, restructuring plan step 14). The
gap analysis writes the spec when this change request is taken up.
**Goal:** 6 (the harness that suits the project)
**Type:** feat (dispatcher telemetry)
**Points:** 8, the plan's estimate; sized again at the gap analysis.
**Depends on:** CR-MDB-148; Crucible 1.1.0's session commands (board-authoritative: read `queue`)
**Labels:** dispatcher, budgets, crucible

## Gap analysis

**Analysed:** 2026-12-29, develop at c893169. **Goal:** 6 (the plans' quotas used economically: its reason 5). **Ruled by
Mainline - Genesis, the user's delegate for design (Sandesh #3558), and by the user on the budget policy (Q17,
option A, Sandesh #3570).**

**The budget policy, as the user ruled (Q17).** Ceilings stay mandatory. A required cap that cannot be guaranteed
refuses the launch, with the reason. No exception is granted for reactive or advisory limits; no cap is downgraded
automatically; no new budget kind is added to the routing.

**What it means for a first pilot (design only; Sandesh #3571).** As measured on 2026-12-29, no candidate program
guarantees a ceiling before it spends, so a role with a required cap is refused on every one:

| Program (Q16) | What it can hold | A guaranteed cap |
|---|---|---|
| Pi | Tokens and cost per message, read as they come | No: reactive only; no native stop; quota not reported |
| Claude Code | `--max-budget-usd`, a reactive stop on its own estimate that can be passed; `--max-turns`, a limit on agentic turns applied before it runs | Not as measured. A turn count alone bounds no cost (Genesis #3573) |
| Codex on the ChatGPT plan | Tokens as a running total; no cost; quota not reported | No: a cost cap cannot even be measured |
| Codex, or any program, on an OpenAI API key | The same, plus OpenAI's hard spend limit on the key, set before it runs and enforced by OpenAI: requests return 429 at the limit | Nearest found, not guaranteed: "Enforcement is not instantaneous, so recorded spend can slightly exceed the configured amount"; the limit is monthly, per key ([Spend limits](https://developers.openai.com/api/docs/guides/spend-limits)) |
| agy | Quota through `agy usage --json`; reactive | No; never trialled |

**As ruled.**

- **A required cap that cannot be held** in its own unit and scope refuses the start, says which capability is
  missing and returns to the orchestrator: no warning in its place, no automatic reroute, no waiver. Existing caps stay
  required: none is turned advisory, and no question or default about a budget's kind is added without the user
  (Genesis #3562, which raises that policy with the user separately). Budgets stay in cost and quota share; no token
  cap without the user.
- **Every limit is reactive; a strict ceiling is unverified for every program** (Genesis #3562). Estimated prices,
  usage that arrives late and a quota shared by an account prove no hard per-session ceiling. Claude Code's
  `--max-budget-usd` is a native reactive stop, not a ceiling: its reference says it "checks the cap against its
  client-side cost estimate, which can differ from your bill", that "spend from subagents counts toward the cap",
  that "spend can pass the cap", and that totals restored on a resume do not count
  ([CLI reference](https://code.claude.com/docs/en/cli-reference)). Its counter includes the program's own sub-agents,
  so it is kept apart from the session's own usage, and the two are never added.
- **G2(a), for limits that can be held:** one warning at 80%; at the limit, stopping comes first, even when a reading
  jumps past it; the owned child's exit is verified; the reason and the final usage seen, or its uncertainty, are
  recorded; no automatic restart. An explicit stop stays distinct from Crucible's provisional *abandoned* after
  silence.
- **Wave budgets stay with the orchestrator.**

**To verify:** a missing or stale reading; a reading that jumps past the limit; overshoot; concurrent sessions; lost
telemetry; a cancellation that is not confirmed.

| Entry point | File and symbol | Today | Intended |
|---|---|---|---|
| Session reports | Crucible 1.1.0's `session-start`, `-state`, `-spend`, `-end`, `quota` (contract §5) | Nobody reports a role agent's session | The dispatcher reports every agent it starts, as `DN-dispatcher-and-routing.md` § The contract with Crucible binds it (points 1–8) |
| The record and the spool | none | — | Under `MODELB_HOME`, beside the project's routing (CR-MDB-146): what the dispatcher started and ended, and the reports not yet sent |
| A role's cap | the routing entry's budget (CR-MDB-146) | Declared nowhere | Held by the dispatcher while the agent runs (G1, G2) |
| A wave's budget | set at the SCRUM (§ Budgets 2) | — | Posted to Crucible by the orchestrator; Crucible shows spend against it; the dispatcher does not hold it |
| Tokens | the provider definition's mapping (CR-MDB-148) | — | Running totals, each message counted once |

**Found:**

- **§ Budgets 1 rules that a budget is in cost and in share of a plan's quota,** with tokens the fact beneath both,
  and Crucible keeps the price table (§ Budgets 3). The dispatcher can hold a cost cap only where the program reports
  a cost (Claude Code, Pi) and a quota cap only where it reports quota (agy). For Codex it sees tokens and no cost, and
  it keeps no copy of the prices (G1).
- **The contract already carries both kinds of cap** on `session-start`: `--cap-cost-usd` and `--cap-tokens`.
- Everything else is settled by the contract and Genesis's rulings: one writer, the launcher; spend reported once a
  minute and at each turn as running totals; unknown never 0; the spool resends only the newest state and spend, never
  an old *blocked*, and never an uncertain run; billed, notional and the harness's own cost kept apart.

**Kept:** § Budgets and telemetry 1–6 (Crucible records and decides nothing; the dispatcher holds the role's cap);
the contract and its §6 rules until Crucible 1.2.0's support is verified (Genesis #3531); CR-MDB-147's ruling on
stopping an owned child.
**Overrides:** under G1(b) only, § Budgets 1.
**In scope:** the session reports, the record, the spool and its resending, the role's cap, quota where reported, the
failure test of the contract (§9). **Out of scope:** the orchestrator's own session (the usage reader, stage two);
holding a wave's budget; any price table.
**Points:** 8. It waits for Crucible 1.1.0.

**The choices as they were put (Sandesh #3557), ruled as above:**

- **G1, a cap the program cannot measure** (a cost cap on Codex, a quota cap on Claude Code or Codex). (a,
  recommended) The dispatcher says before it starts the agent that the cap is not held, records it as unenforced, and
  starts it; the orchestrator, which routed the role there, answers for it. (b) A role's entry may also carry a token
  cap, which the dispatcher always holds: enforceable everywhere, but a third unit beside § Budgets 1's two, which
  needs the user's consent.
- **G2, at the cap.** (a, recommended) At a stated share of the cap (80%) the dispatcher reports it as a state's
  message; at the cap it stops the child it owns, verifies the exit and ends the session *abandoned*, the cap named
  as the cause; it never starts the agent again. (b) It reports the cap reached and lets the agent finish.

## The need

- **Who has it:** the user, who pays per plan and per token, and the orchestrator, who adapts the routing from what
  agents cost.
- **What happens today:** nobody counts an agent's tokens or holds it to a budget, and the board records no session.
- **Evidence:** `docs/research/DN-dispatcher-and-routing.md` § Budgets and telemetry 1–6; Crucible's 1.1.0 wave
  (its change requests 323–329), which carries the session and price commands; the trials, where both programs report
  tokens as structured output in their non-interactive modes.

## For the gap analysis

- Budgets per role (the routing configuration) and per wave (set at the SCRUM); none per change request.
- A session report: provider and model, plan or pay-per-token, tokens by category, any cost the harness reports, the
  role's cap; the exact commands are Crucible's.
- Crucible records and shows; it decides nothing and stops no agent.
- This change request waits for Crucible 1.1.0 to ship.
