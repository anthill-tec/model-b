---
name: shutdown
description: End-of-run teardown for a Model-B orchestrator session (Mainline or Track). Brings ONE orchestrator down cleanly — finishes its active step, finishes its plan's active cycle on the Crucible board, leaves no dangling commits (a Track merges its CR only on Mainline's user-approved sign-off, otherwise leaves it open), acks, and STOPS ITS OWN WAKE WATCHER LAST. Graceful by default; an `emergency` flag (power-failure-class) switches to immediate fast-abort. Use when the user types "/shutdown", says "shut down", "stand down", "end of day, close out", "wind down the orchestrators", or when a Track receives a shutdown directive from Mainline.
---

# Shutdown — end-of-run orchestrator teardown

A run (or a day) is ending. This skill brings ONE orchestrator session down **cleanly**:
it finishes whatever it is mid-doing, settles its working folder (no dangling/uncommitted
work), tells the rest of the team it is safe to stop, and — as the **final** act —
stops Sandesh's wake watcher it owns, confirms it has stopped, and only then unregisters its
address — never together (see § The common final step).

**Two modes, chosen by the `emergency` flag:**

- **Graceful (default)** — finish the active step, finish the plan's active cycle (except a last
  cycle awaiting the pre-merge gate, which stays active), commit so nothing dangles (a Track
  merges its CR back only on Mainline's user-approved sign-off, otherwise the CR stays open),
  ack, then stop the watcher. Nothing is abandoned.
- **Emergency** (`emergency` in the command/directive — power failure, host going down) —
  close only the active write so nothing is left half-written, **fast-abort** the rest
  (skip finishing the active cycle, no merge), best-effort ack, then stop the watcher. Fast-abort is
  permitted **only** here.

**Role asymmetry is the point of this skill:**

- **Mainline** is shut down by the **USER**. It dispatches the shutdown to the Tracks and
  tears *itself* down **only after every active Track has acked / shows down**. It is the
  LAST orchestrator to go.
- **Track** is normally shut down by **MAINLINE** (a Sandesh `directive`) and **acks back to
  MAINLINE** that it is safe to stop (or to the USER if the command came on its own session).
  A Track never tears down before its active cycle is finished (except a last cycle awaiting the
  pre-merge gate) and its worktree committed, unless told to emergency-stop.

**The one overridden rule:** during a session Sandesh's wake watcher stays up — the
harness's Sandesh extension supervises it, and you only ever start it again once after exit 1
or a signal (per `sandesh.md`). **Shutdown is the single exception** — its final step stops
the watcher, by your address, and leaves it stopped. Keep the watcher ALIVE through the whole
teardown (you need it to receive acks and a possible late emergency-stop); stop it only once
everything else is done.

---

## Step 0 — Resolve context (role + project) + the emergency flag, BEFORE anything else

Unlike `/bootstrap` — which ESTABLISHES identity at session start and so takes the role as its
verb — `/shutdown` runs on an **already-running** session whose role is **already known**, so it
takes **no role argument**. A shutdown is always contextual:

- typed on the orchestrator's own command line ⟹ this session already knows whether it is
  Mainline or Track N (from its bootstrap, carried context, and Sandesh address);
- delivered as a Sandesh `directive` ⟹ it was addressed to one specific orchestrator — the one
  now acting on it.

1. **Role — resolve from this session's established identity, NOT an argument.** Use the role
   fixed at bootstrap or stated in the carried context; failing that, your Sandesh address
   (`Mainline - <Project>` ⟹ Mainline, `Track <N> - <Project>` ⟹ Track N). It selects your
   branch below (2A Track / 2B Mainline). A running orchestrator always knows this; only if one
   genuinely cannot, ask.
2. **Project** — `<Project>` is the Sandesh project, read in Step 0.5 from `SANDESH_PROJECT`.
3. **Emergency flag — the only argument that matters.** Scan the command/directive for
   `emergency` (or `--emergency`). Present ⟹ **EMERGENCY** (Step 1B); absent ⟹ **GRACEFUL**
   (Step 1A). A Mainline-dispatched directive carries the flag in its subject/body; the Track
   inherits it.
4. **Who issued it** — the User (on this session) or Mainline (a Sandesh `directive`). Fixes your
   **ack target** (Step 2/3): Mainline-issued ⟹ ack Mainline; User-issued on your own session ⟹
   ack the user.

---

## Step 0.5 — Read your role's rules (BOTH roles)

Before tearing anything down, **load and read the rules that bind your resolved role** —
exactly as bootstrap requires — so the teardown is performed the way YOUR role must perform
it. Mandatory, not a skim. In order:

1. The `model-b` references:
   1. `~/.agents/skills/model-b/references/orchestration-common.md` — universal orchestrator rules (EVERY role).
   2. Your role file: Mainline → `~/.agents/skills/model-b/references/orchestration-mainline.md` ·
      Track → `~/.agents/skills/model-b/references/orchestration-track.md`. (A Solo orchestrator follows Mainline.)
   3. `~/.agents/skills/model-b/references/sandesh.md` — the channel mechanics for the ack + (Mainline) the
      collect-acks loop.
2. The project's `AGENTS.md` (its conventions) and `.env` (its identity — the naming registry;
   read with the harness's built-in file read, as lean-ctx refuses a secret path such as `.env`).
   Take the identity from the registry keys, by name:
   - **Sandesh project** — `SANDESH_PROJECT`. `<Project>` in this skill is the value of `SANDESH_PROJECT`, exactly as written (case- and space-sensitive).
     Your address is `Mainline - <Project>` or `Track <N> - <Project>`, and every `sandesh`
     CLI call (`addressbook`, `fetch`, `send`, `reply`, `unregister`, …) passes `--project <Project>`.
   - **Crucible own-run id** — the project's `$WORKFLOW_ORCHESTRATOR`, for every role: `.env`
     holds the Mainline (or Solo) value, and a Track's launch sets its own,
     `track<N>-<PROJECT_TOKEN>`.
   - **Crucible client** — the project's stack client, resolved through Crucible's installed
     manifest `~/.crucible/crucible-clients.json`: its `clients` entry for a stack in
     `PROJECT_STACKS` (any one: every stack client carries the plan verbs) names the client
     file. The entry key is the stack name, except quarkus and java, which share the `mvn`
     entry (`mvn-crucible.py`). `<client>` below is that path.
     `<client> plans` shows your plan's active cycle (its id and label); `<client> next` shows
     what is ready.
   - **Crucible project key** — `CRUCIBLE_PROJECT_KEY`. An empty value means the project is not
     yet registered in Crucible: do the Setup section of the root project's `AGENTS.md` when
     it has one, and otherwise (a project scaffolded before the board held the queue) its
     README's setup tasks; never read the empty board `plans` then returns as idle.
3. The root project's stack skills' orchestrator references —
   `references/orchestration.md` in each `.agents/skills/<name>/` that has one, whatever the
   skill's name: standing rules this teardown obeys. A project with none notes it and skips.

   Where the project has none but still has a `docs/memory/` and one of its stacks declares a
   stack skill, tell the user to run `modelb-axi migrate` at the project root to render its stack
   skills; a project none of whose stacks declares a stack skill (python, bun) is not pointed
   there. Nothing is read from `docs/memory/`.

**Fallback** — a project with no `.env` registry, or a missing key other than
`WORKFLOW_ORCHESTRATOR`: take the same value from the project's `AGENTS.md`; a value found in
neither, ask the user once. The orchestrator id is the environment's `$WORKFLOW_ORCHESTRATOR`,
which bootstrap checked; it is never taken from anywhere else. A project with no
stack-skill orchestration reference is noted and skipped. Nothing here is an error.

If a later step conflicts with a role rule, the **role rule wins** — re-read rather than guess.

---

## Step 1 — Classify the shutdown (BOTH roles)

The active-step rule applies to **both** modes and comes first, always:

- **Close the active step.** If a tool thread is mid-flight — a file write/edit, a commit,
  an in-progress agent — let it finish so nothing is left half-written or a repo half-mutated.
  Never begin teardown on top of an open write. This holds even in an emergency (a corrupt
  half-written file helps no one).

Then branch:

### Step 1A — GRACEFUL (default)

Nothing is abandoned. A graceful shutdown finishes the plan's active cycle, except when that
cycle is the last one and its pre-merge gate has not run: that cycle stays active and is reported
as "awaiting the pre-merge gate". Then you settle the repo, ack, and only then stop the watcher.
Proceed to your role branch (2A Track / 2B Mainline).

### Step 1B — EMERGENCY (`emergency` flag set)

Host is going down (power failure, forced stop). After closing the active write:

- **Fast-abort** the rest — do NOT finish the active cycle, do NOT attempt a CR merge. No
  reconciliation: the fast-abort skips it.
- Preserve in-progress work where cheap: leave the worktree intact or stash it (so the
  next run can resume); do NOT force a merge. A solo orchestrator, with no worktree, leaves its
  feature branch in the main tree as it is, or stashes it there.
- Best-effort ack (Step 2/3) naming what was left mid-flight.
- Then the common final step (stop the watcher). Speed over completeness — but never skip
  closing the active write, and never machine-wide-kill.

---

## Step 2A — TRACK shutdown

Tracks exist only when `ORCHESTRATION_MODE` is `multi:<N>`, so the worktree steps below apply
under `multi:<N>`; a solo orchestrator has no Track and follows Step 2B (see § Guardrails).

**Graceful (1A):** your session is in the main tree; the CR's worktree is `.worktrees/<cr>`.

1. **Finish the active step** (Step 1) — wait for any in-flight write/tool thread to close.
2. **Mid-CR with an active cycle on the plan? ESCALATE first, do NOT abruptly stop.** Tell Mainline
   you are mid-cycle —
   `sandesh send --project <Project> --from "<your address>" --to "Mainline - <Project>" --kind request --subject "…" --body "…"`:
   *"Track N got a shutdown; mid CR-XXX, active cycle <label>. Non-emergency → I'll
   finish the active cycle (unless it is the last one, awaiting the pre-merge gate), commit the
   worktree and ack; the CR stays open unless you relay the merge sign-off. Say `emergency` if
   you need an immediate stop."*
   - **Non-emergency (default):** keep working — finish the plan's active cycle, except a last
     cycle awaiting the pre-merge gate. You never finish a CR on your own: its merge needs
     Mainline's user-approved sign-off (`orchestration-track.md`). Without it, a graceful
     shutdown mid-CR commits the worktree, reports its state, and leaves the CR open.
   - **Where Mainline relays an approved finish:** bring the CR's worktree branch level with
     develop with `~/.agents/scripts/worktree-flow.py sync --cr <cr>` (it merges develop in, to
     behind=0), then, from the main tree, `~/.agents/scripts/worktree-flow.py finish --cr <CR>`
     (merge-not-rebase), then
     `modelb_worktree_exit`. (worktree-flow emits a TOON envelope on stdout; the human board
     is on stderr.)
   - If Mainline/User replies with an emergency/immediate-stop → switch to the **Emergency**
     path below.
3. **No dangling work.** Ensure the CR's worktree is clean: **commit any uncommitted changes**
   in it (never leave WIP on disk) — `git -C .worktrees/<cr> status --porcelain` empty. Where
   the finish was approved, confirm the CR is merged (no unmerged commits left stranded on the
   feature branch).
4. **ACK that you are safe to shut down** — to **Mainline** (`sandesh reply --project <Project>
   --from "<your address>" --to-msg <id> …` threaded under the shutdown directive, or
   `sandesh send --project <Project> --from "<your address>" --to "Mainline - <Project>" …`),
   or to the **user** if the command came on this session:
   *"Track N safe to shut down — CR-XXX open at <sha>, active cycle <label>, worktree committed
   (or: CR-XXX merged @ <HEAD> on the relayed sign-off / no carried work)."* The ack IS the
   shutdown indicator. The ack names the facts the Track found overtaken, raised to Mainline.
   A Track writes no fact. After the ack, unregister the orchestrator from Crucible (see
   § Unregister the orchestrator from Crucible).
5. **LAST — stop your own watcher, confirm it has stopped, then unregister — never together**
   (see § The common final step).

**Emergency (1B):**

1. Close the active write only.
2. Fast-abort — leave the worktree as-is or `git -C .worktrees/<cr> stash`; no finishing of the active cycle, no merge.
3. Best-effort ack to Mainline: *"Track N EMERGENCY-stopped — CR-XXX left at <state>, worktree
   preserved/stashed for resume."* Then, best-effort, unregister the orchestrator from Crucible
   (see § Unregister the orchestrator from Crucible).
4. **LAST — stop your own watcher, confirm it has stopped, then unregister — never together**
   (see § The common final step).

---

## Step 2B — MAINLINE shutdown

The command is issued **directly by the User**. Mainline orchestrates the team's teardown
and goes **last**.

1. **Dispatch the shutdown to ALL active Tracks — propagating the `emergency` flag.** A Mainline
   shutdown is NEVER just Mainline. From
   `sandesh addressbook --project <Project> --format toon --fields address,status,listening`
   take every active track and send a directive (`sandesh send --project <Project> --from "<your address>"
   --kind directive --to all-tracks …`, or `--to` each) telling them to shut
   down so each runs its own Step 2A. **If the User's shutdown carried `emergency`, the directive
   to EVERY track MUST carry `emergency` too** — the host is going down and takes the tracks with
   it, so they fast-abort rather than drain. A graceful Mainline shutdown dispatches a graceful
   track shutdown. State per-track context (CR status, queue for next run).
2. **WAIT for every active Track to ACK safe-to-shutdown — keep your watcher ALIVE for this.**
   Acks arrive as Sandesh mail; your watcher wakes you on them and you fetch as normal; the
   watcher stays up until *your* final step. Two convergent signals, use both:
   - the explicit **ack** from each track, AND
   - the Sandesh **active-state**: in the toon addressbook, a track that has shut down no longer
     shows `status` `active` or `listening` true. Cross-check acks against the roster.
   **Do not proceed to your own teardown until every active track has acked AND/OR shows down.**
   A track that escalated "mid-cycle, draining" is not done — wait for its final ack (or, if
   the User declared emergency, dispatch the emergency flag and accept best-effort).
3. **No dangling work on the integration tree.** `git status --porcelain` on develop must be
   empty — **commit** any uncommitted design-doc/spec work (commit-design-docs-promptly).
   Push is the User's call — ask, or follow the standing rule. (Emergency: commit if safe;
   only true power-failure justifies skipping.)
4. **Report to the USER** — all tracks confirmed down (ack + active-state), develop HEAD +
   ahead/behind, and what is queued/locked for the next run. Before the report, list the
   category the project's `.env` names in `KNOWLEDGE_CATEGORY` (the project's `AGENTS.md` names
   it otherwise), and reconcile each fact the run overtook (`orchestration-common` § "Memory").
   The report to the user names what changed. After the report, unregister the orchestrator
   from Crucible (see § Unregister the orchestrator from Crucible).
5. **LAST — stop Mainline's OWN watcher, confirm it has stopped, then unregister — never
   together** (see § The common final step).
   Mainline is the final orchestrator down.

**Emergency (Mainline):** dispatch the emergency directive to all tracks immediately;
collect best-effort acks / confirm via active-state within a short bound rather than waiting
on a full graceful drain; commit develop if safe (else fast-abort); unregister the orchestrator from Crucible,
best-effort; then stop the watcher,
confirm it has stopped, and only then unregister — never together (see § The common final step).

---

## Unregister the orchestrator from Crucible — the last Crucible act

Once the session's other Crucible work is done (every run ingested, every board write made),
and before the common final step, unregister the orchestrator that `/bootstrap`
registered: `python3 <client> unregister --agent "$WORKFLOW_ORCHESTRATOR"`. Nothing touches
the board after it.

- **Graceful:** every role does it, after its ack or report, as the step before the watcher
  stop.
- **Emergency:** best-effort — one attempt, after the best-effort ack, so a crashed or retired
  lane leaves no row it could have removed. A failure is noted in the ack, never retried.

---

## The common final step — stop, confirm, then unregister

For **every** orchestrator, the final action is to stop Sandesh's wake watcher it owns, confirm it
has stopped, and only then unregister its address. The stop is this step's documented exception to
keeping the watcher up, and it applies ONLY here, at a confirmed shutdown's last step.

- **Why last:** you need the watcher alive throughout the teardown — a Track to receive a
  late emergency-stop, Mainline to receive every track's ack. Stop it only when everything
  else (drain, merge, commit, ack/report) is done.
- **Never** a machine-wide or broad process kill — it would take down OTHER orchestrators'
  watchers. Stop only the one you own.

1. **Stop your own watcher, by your own address,** through Sandesh's extension — or with its command,
   `/sandesh-watcher stop <your address>`. Always name your address: a stop without one would
   reach another identity's watcher.
2. **Confirm with `sandesh addressbook --project <Project> --format toon --fields address,status,listening`**
   that your address no longer shows `listening` true.
   - If it still does, read it again after a few seconds, a bounded number of times, for no longer
     than about a minute (Sandesh's heartbeat staleness): at most 6 re-reads, each its own call (a
     short `sleep`, then one addressbook read). Never a shell loop, open-ended or bounded.
   - If it is still listening after that, a watcher this session does not own holds the address.
     Check `/sandesh-watcher status`, report the address's state to the user, and do not unregister.
3. **Only then run `sandesh unregister --project <Project> --address "<your address>" --as "<your address>"`,**
   with a 30-second time bound (the shell tool's own timeout argument, not a `timeout` wrapper,
   which the permission policy asks about), and confirm the address now shows `status` inactive.
   - An unregister that answers with a tombstone (exit 3) has not unregistered: a watcher was still
     live. Go back to step 2 once, and run it again once the address reads offline. A second
     tombstone is reported to the user, never retried again.
   - An unregister that has not returned within its time bound, or that leaves the address `active`,
     is reported to the user with the address's state. The next `/bootstrap` finds the address
     active and skips registering it.

**The two are separate calls, one after the other.** Each waits for the previous one's result. They
are never issued together: not as tool calls in one parallel batch, and not in one shell command
(the latter guards against a future `sandesh` stop verb).

Next run, `/bootstrap` brings you back (it registers you and starts the watcher again).
Shutdown stops; bootstrap revives.

---

## Guardrails

- **Never tear down mid-write.** Close the active step first — graceful AND emergency.
- **Fast-abort (skip finishing the active cycle + CR merge) is permitted ONLY under the `emergency` flag.**
  A normal shutdown ALWAYS finishes the plan's active cycle, except a last cycle awaiting the
  pre-merge gate, and commits a clean tree; a Track merges
  its CR back only on Mainline's user-approved sign-off, and otherwise leaves the CR open.
- **No dangling work at shutdown** — a clean tree (a Track's is its worktree); an approved CR merged;
  WIP committed (or, emergency-only, stashed/preserved).
- **Acks route by role** — a Track acks MAINLINE (or the user if the command came on its own
  session); Mainline reports the USER. Do not cross these.
- **Mainline goes last** — it shuts down ONLY after every active Track has acked / shows down.
  Never abandon a track mid-cycle in a non-emergency.
- **Stop ONLY your own watcher**, by address, as the LAST step; confirm it has stopped, and only
  then unregister — never together (see § The common final step). This is the
  sole place the watcher is stopped on purpose — everywhere else, a stopped watcher is a bug.
- A **Solo** orchestrator (`ORCHESTRATION_MODE` is `solo`: no tracks, no worktrees) follows the
  MAINLINE branch with the Track-dispatch + wait-for-acks steps inert: settle develop, report to
  the user, stop its watcher. A CR in flight lives on its feature branch in the main tree, not in
  a worktree: commit its WIP there and leave the CR open. Only on the user's approved sign-off,
  merge develop into the feature branch while on it, to behind=0, then `git flow feature finish`.
