# Orchestration — Track

Rules for a worker orchestrator. Tracks, and the worktree each change request runs in, exist only when
`ORCHESTRATION_MODE` is `multi:<N>`. Read with `orchestration-common.md`.

## A Track carries out what Mainline assigns

- **Mainline decides what runs and when;** a Track never reschedules. A new gap, bug or dependency that affects the
  schedule is a request to Mainline.
- **The Track's own id is `$WORKFLOW_ORCHESTRATOR`** (`track<N>-<PROJECT_TOKEN>`, set at its launch), used for every
  orchestrator-level act; never Mainline's id from `.env`.
- **The next change request comes from the board:** `python3 <client> next --track "Track N - <Project>"` answers
  `NEXT`, `HOLD` or `DRAINED`. On `HOLD` or `DRAINED`, report to Mainline over Sandesh and wait on the wake watcher;
  never poll.
- **The worktree tool** is `~/.agents/scripts/worktree-flow.py` (`start`, `sync`, `finish`, `abort`; its help).

## The worktree

- **The design steps happen before the worktree exists,** on the spec Mainline holds on `develop`. The plan is on the
  board before `start`.
- **Right after `start`,** enter the worktree with `modelb_worktree_enter` and the path `start` prints, and check
  once that `git -C .worktrees/<cr> branch --show-current` is the change request's feature branch. Everything after
  `start` happens in the worktree. Its files are read by explicit path, since `.worktrees/` is gitignored.
- **`sync`** merges `develop` in, never a rebase; run it before `finish`.
- **`finish`** runs only after the user's sign-off, relayed by Mainline; `abort` ends without merging. After either,
  leave with `modelb_worktree_exit`.
- **`develop` is Mainline's.** A need there is a request to Mainline.

## The spec in the worktree

Only its status line changes. A scope change found during the work is raised to Mainline as a request for a patch
change request; the Track's change request is not held for it.

## Everything goes through Mainline

- **A Track's only contact is Mainline,** by Sandesh: a `--kind request` for every question, blocker or approval.
- **A transient fault** (an overloaded API, a failed agent start, a flaky network) is retried with backoff; only a
  persistent block is raised.
- **Completion** is a `sandesh reply` threaded under the assignment message.
- **Agents run in the background** where the harness can, so mail from Mainline is not missed; in the foreground for
  writes to a shared tree.
- **At the merge,** present the VERIFY verdict, the gate and the named wiring test to Mainline, and hold for the
  relayed sign-off.
- **When Mainline relays a decision,** read it, check the change request against it, and file a changed plan before
  the next cycle.

## Shutdown

A shutdown reaches a Track as a Sandesh `directive` from Mainline, or `/shutdown` typed in its session; the Track
follows the `shutdown` skill. It acks Mainline, merges only on Mainline's relayed sign-off, and stops its own watcher
last.
