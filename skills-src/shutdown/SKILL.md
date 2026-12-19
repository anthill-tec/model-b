---
name: shutdown
description: End-of-run teardown for a Model-B orchestrator session (Mainline or Track). Brings ONE orchestrator down cleanly — finishes its active step, finishes its plan's active cycle on the Crucible board, leaves no dangling commits (a Track merges its CR only on Mainline's user-approved sign-off, otherwise leaves it open), ends the services the session started, acks, and STOPS ITS OWN WAKE WATCHER LAST. Graceful by default; an `emergency` flag (power-failure-class) switches to immediate fast-abort. Use when the user types "/shutdown", says "shut down", "stand down", "end of day, close out", "wind down the orchestrators", or when a Track receives a shutdown directive from Mainline.
---

# Shutdown

Brings one orchestrator session down cleanly. It takes no role argument: the session knows its role from its
bootstrap or its Sandesh address. The only argument is `emergency`, typed or carried in Mainline's directive.

- **Graceful (the default):** nothing is abandoned.
- **Emergency** (the host is going down): close the active write, then stop fast. Fast-abort is allowed only here.

Mainline is shut down by the user, sends the shutdown to every Track, and goes last. A Track is shut down by
Mainline's directive and acks Mainline, or the user if the command was typed in its own session.

## Step 0 — The rules and the identity

Read `orchestration-common.md`, the role's file and `sandesh.md`, the project's `AGENTS.md`, and the identity from
`.env` (`SANDESH_PROJECT`, the client from `~/.crucible/crucible-clients.json`), as bootstrap does. The role's rules
win over this skill.

## Step 1 — Close the active step

Let any write, commit or running agent finish. Never tear down on top of an open write, even in an emergency.

## Step 2 — The work in flight

**Graceful:**

- **The plan's active cycle is finished,** except the last cycle while its pre-merge gate has not run: it stays
  active and is reported as awaiting the gate.
- **Nothing dangles:** the change request's tree is committed (a Track's worktree, a Solo orchestrator's feature
  branch in the main tree), and `develop` is clean. Design documents are committed; pushing is the user's call.
- **A change request merges only on the user's sign-off** (relayed by Mainline to a Track): `develop` merged in to
  behind=0, then `git flow feature finish`, or `~/.agents/scripts/worktree-flow.py sync` and `finish`, then
  `modelb_worktree_exit`.
  Without a sign-off it stays open.
- **A Track mid-cycle** first tells Mainline it is finishing the cycle, and switches to the emergency path if
  Mainline or the user says so.

**Emergency:** do not finish the cycle or merge. Leave the tree as it is, or stash it, so the next run resumes.

## Step 3 — The services the session started

Everything the session started is a project service (user ruling 2026-12-19): development servers, background
processes, polls, review pages (Lavish sessions), browser tabs and bridges. For each one on the session's list:

1. end it through its own tool (`lavish-axi end`, the process supervisor's kill, `chrome-devtools-axi`, the
   project's services skill);
2. remove what it left: its pages, scratch folders under `/tmp`, logs;
3. remove `test-reports/<agent>/` for each chore or survey agent the session ran.

Never kill a process the session did not start, nor one the user can see without saying so first. Emergency: end
them, and leave the clean-up to the next run, saying so in the ack.

## Step 4 — Mainline: the Tracks

Mainline sends a `--kind directive` to every active Track in the addressbook (`--to all-tracks`), carrying
`emergency` when the user's command did, and the state each Track should know. It then waits, its watcher alive,
until every Track has acked and the addressbook no longer shows it listening. A Track that is finishing its cycle
is not done until its final ack. In an emergency, Mainline accepts best-effort acks within a short bound. A Solo
orchestrator skips this step.

## Step 5 — The knowledge store

Mainline or Solo lists the category and reconciles each fact the run overtook (`orchestration-common` § Memory). A
Track names in its ack the facts it found overtaken, and writes none. Skipped in an emergency.

## Step 6 — Ack or report

- **A Track acks Mainline** (a `sandesh reply` under the shutdown directive): safe to shut down, with its change
  request's state, its commit and its cycle, or no carried work. The ack is the signal that it is down.
- **Mainline or Solo reports to the user:** every Track down, `develop`'s head and its distance from origin, the
  services ended, what changed in the knowledge store, and what is queued for the next run.

The ack or report comes before the Crucible unregister.

## Step 7 — Unregister from Crucible

`python3 <client> unregister --agent "$WORKFLOW_ORCHESTRATOR"`: the session's last Crucible act. In an emergency,
one attempt; a failure is named in the ack, never retried.

## Step 8 — Last: stop the watcher, confirm, then unregister the address

Kept alive until now, to receive acks and a late emergency stop. Each of these is its own call, after the previous
one's result; never two in one batch or one command.

1. **Stop your own watcher, by your own address,** through Sandesh's extension (`/sandesh-watcher stop <address>`).
   Never a broad process kill.
2. **Confirm** with `sandesh addressbook --project <Project> --format toon --fields address,status,listening` that
   the address is no longer listening. If it still is, read again a few seconds later, at most six times; then
   report the address's state to the user and do not unregister.
3. **Unregister:** `sandesh unregister --project <Project> --address "<address>" --as "<address>"`, with a 30-second
   bound from the shell tool's own timeout, and confirm the address is inactive. A tombstone (exit 3) means a
   watcher was still live: confirm once more, and try once more; a second one is reported, never retried.

The next `/bootstrap` brings the session back.
