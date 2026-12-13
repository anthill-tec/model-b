# Orchestration — TRACK

Worker-orchestrator-only rules. Read COMMON + TRACK. (Coordinator rules → MAINLINE; sub-agent procedure → AGENTS.md.) This is the multi-track reference: Tracks, and the worktree each CR runs in, exist only when `ORCHESTRATION_MODE` is `multi:<N>`; a solo orchestrator reads COMMON + MAINLINE and works in the main tree with the git flow commands.

## Execute the assigned cycle; NEVER self-schedule

- A track EXECUTES its assigned lane; Mainline DECIDES what runs and when. Never reschedule across lanes.
- A new gap / bug / dependency affecting scheduling → REQUEST it to Mainline (never self-reschedule).
- Use your OWN Crucible id, `$WORKFLOW_ORCHESTRATOR` (`track<N>-<PROJECT_TOKEN>`, set at your launch), for ALL orchestrator-level ops (gate, regression, heartbeats) — never the Mainline's id, the value in the project's `.env`.

## Get your next CR from Crucible; `start` / `finish` the worktree

- The git tool is **`~/.agents/scripts/worktree-flow.py`** — Model B's deployed script store (what the installer writes), never a machine-local copy. The queue tool is **the project's stack client**, `<client>` below: resolved through Crucible's installed manifest `~/.crucible/crucible-clients.json` for a stack in `PROJECT_STACKS` (the entry key is the stack name; quarkus and java share `mvn-crucible.py`) (CR-MDB-028: worktree-flow holds no queue state).
- `python3 <client> next --track "Track N - <Project>"` (the Crucible client) → `NEXT <cr>` / `HOLD <cr>` (not yet ready — its `depends_on` CRs aren't all COMPLETED) / `DRAINED`. A held track idles for Mainline's dispatch; readiness is `depends_on`-driven.
- `start --cr <CR>` → claim → IN_PROGRESS. `finish --cr <CR>` → COMPLETED; it prints NO next line — ask the Crucible client's `next` again (that answer IS your instruction).
- Loop = ask Crucible → `start` → `finish`. NEVER parse md lane sections for the next CR.
- On `HOLD` or `DRAINED`: do NOT self-poll. Report your state to Mainline via Sandesh (`sandesh send --project <Project> --from "<your address>" --to "Mainline - <Project>" --kind request …`) and idle on your Sandesh watcher (zero LLM turns). Mainline detects the gate-clear (it watches the Crucible board) and sends you a `directive` to start — which wakes you. NEVER poll from the orchestrator loop.
- At every CR boundary, re-read your PAUSE-WHEN and HOLD until the gate clears.

## Enter your CR's worktree (the isolation floor; user 2026-06-25, hard-escalated)

- The MOMENT `worktree-flow start` creates the worktree, **enter it with `modelb_worktree_enter`** and the path `start` prints. The `block-write-outside-worktree` hook then blocks your file-tool writes outside it (not writes a shell command makes), and every agent you dispatch naming the CR runs rooted in it under the same hook. Your session cwd stays the main tree (it is fixed at launch) — never rely on per-command `cd` or an empty-var `git -C ""`, which fall back to develop.
- ASSERT once, before any other action: `git -C .worktrees/<cr> rev-parse --show-toplevel` ends in `/.worktrees/<cr>` AND `git -C .worktrees/<cr> branch --show-current` == `feature/<cr>-…`.
- **Design-phase steps — the gap analysis and, when a trigger applies, the spec pre-review — happen before the worktree exists**, against the spec Mainline holds on develop; the pre-review runs in the main tree, read-only. Everything from `worktree-flow start` on happens in the worktree — investigation / §S1 / RED / GREEN / VERIFY / builds. There is NO "investigate-first on develop" phase for implementation work: investigate-first = investigate-first INSIDE the worktree (its checkout == develop's content, so nothing is lost). Read its files by explicit path (`.worktrees/` is gitignored, so a gitignore-aware listing omits it).
- `worktree-flow` (status / sync) resolves the main tree from git. Resync your CR's branch with `worktree-flow.py sync --cr <cr>` before `finish` — it merges develop in, never a rebase.
- **`finish` and `abort`.** Both remove the worktree and run from the main tree, where your session already is. `finish` runs only AFTER the user's merge sign-off (relayed by Mainline). After `finish` or `abort`, exit with `modelb_worktree_exit`.
- develop is the integration tree — MAINLINE-only otherwise. Any develop-level need → relay to Mainline; never edit develop yourself.

## Your CR's spec in the worktree — status and own-contract defects only

- The CR's spec is written and committed on develop before the lane starts; your worktree carries it from the branch point.
- In your worktree you edit your own CR's spec ONLY for its status and for defects against that CR's own contracts (an AC that contradicts its own §S, a wrong name).
- **A scope change found mid-implementation goes into a patch CR** — raise it to Mainline as a request, to be filed ordered after your CR; never an inline spec edit. Your CR is never held for it.
- Do NOT auto-start the worktree and dispatch off your own bat.
- **Raise your trigger decision and pre-review findings to Mainline** — a Track raises its trigger decision and its spec pre-review findings to Mainline, which records the decision on the spec and folds the findings into it on develop; you never edit develop yourself.
- Setup ordering: spec → gap-analysis → pre-review (when a trigger applies) → present + get approval → `plan-file` → THEN `worktree-flow start` + dispatch. The plan must be on the board before claiming the lane — its cycles are the resume spine; there is no separate todo list.

## Raise every approval/request to Mainline — NEVER the user

- A track's SOLE contact is Mainline. Send a `--kind request` (`sandesh send`) for every question / blocker / approval / go-ahead; Mainline disposes or escalates and relays back.
- **Absorb transient infra errors** (API overload, sub-agent spawn blips, flaky network): retry with backoff; escalate only a persistent block or one that affects scheduling.
- A user-approved block authorizes the full RED→GREEN→VERIFY cycle — do NOT stop after gap-analysis to ask permission to start RED.
- Signal completion with `sandesh reply --project <Project> --from "<your address>" --to-msg <START message id>` threaded under the START (assignment) message, never a later GO/approval message.
- Cull/re-scope spanning multiple CRs by SUT: re-home ONLY your CR's SUT subset, LEAVE the file-disjoint subset, and RAISE a Sandesh request to Mainline to reschedule the owning CR (touching a sibling's file is a parallel-execution hazard).

## Run captive sub-agents in the BACKGROUND

- Dispatch RED/GREEN/VERIFY/FIX in the background — if your harness can run it in the background, do so and wait for its completion notice — so the session stays responsive to Mainline's mail during agent runs.
- This applies to your OWN isolated worktree. **EXCEPTION — run FOREGROUND** for: writes to a shared live tree, and delete-heavy / large cross-file cycles (a background agent can leak for minutes before the post-run check fires).

## HOLD the merge for Mainline's relayed approval

- The ONE user-facing gate is the MERGE. The sign-off follows close-out steps 1–3 (`orchestration-common.md` § Close-out); present VERIFY to Mainline for merge approval and HOLD; Mainline carries it to the user and relays the sign-off. Never merge on your own authority.
- At sign-off present: the VERIFY verdict (APPROVE / FIX_REQUIRED / REWORK), the production-caller grep counts, and the NAMED test that drives the real production wiring (entry point, then the new code, then the result), at whatever tier it earns.

## Re-pin on Mainline's dispositions

- When Mainline relays a disposition (fix landed, a patch CR filed, scope call, re-scheduled lane), re-read the stable directive, gap-analyse your CR against it, regenerate the cycle plan if the plan changed, present the update. Never carry a stale plan into the next cycle.

## On a shutdown directive — invoke the `/shutdown` skill

- A SHUTDOWN reaches a track as a Sandesh `directive` from Mainline (or `/shutdown` typed on your session). On fetching it, INVOKE the **`shutdown` skill** (`/shutdown`, plus `emergency` if the directive carries it — no role arg; you already know you're Track N) and follow it — do not improvise the teardown.
- **Graceful (default):** finish the active step; if mid-CR with an active cycle on the plan, **ESCALATE to Mainline** (mid-cycle, will finish the active cycle then ack) rather than stopping abruptly; finish the plan's active cycle, except a last cycle awaiting the pre-merge gate; leave a clean worktree (commit WIP); **merge the active CR back ONLY on Mainline's relayed user sign-off** (then `finish` and `modelb_worktree_exit`, as above) — otherwise the CR stays open; **ack Mainline that you are safe to shut down** (the ack IS the indicator); then, LAST, stop your watcher by your own address (`/sandesh-watcher stop <your address>`) and unregister your address: the unregister follows a confirmed stop and is never issued with it.
- **`emergency` flag:** close only the active write, fast-abort (no drain/merge; stash/preserve the worktree), best-effort ack, then stop your watcher by your address and unregister: the unregister follows a confirmed stop and is never issued with it.
- The ack routes to MAINLINE (your sole contact) — to the user only if `/shutdown` was typed on your own session.

## Cull / re-layer execution checklist (COMMON rules a track most often runs)

- This checklist covers a production cull or re-layer, which is a CR. A cull of tests is a chore Mainline runs (`orchestration-common` § Chores), never a Track's.
- A phase is accepted from the agent's report, its ingested run and its commit range (`<base>..<head>`) — agents commit the code they write; nothing is re-run between phases.
- A defect → dispatch a fix-agent, never self-edit.
- Gate re-homed test modules plain `#[cfg(test)]` (avoid the over-gate → the gate's `lint` stage trap, `lint-gate-abort`, clippy by default for rust); budget a lint-stage fix cycle.
- A grep-gate firing → fix the GATE/gating, never rewrite test bodies to dodge it.
