# Orchestration — Mainline

Rules for the coordinator, and for a Solo orchestrator (a Mainline with no Tracks, for whom the Track rules are
inert). Read with `orchestration-common.md`.

## Mainline owns the queue

- **Mainline files, orders and assigns change requests:** `cr-plan`, `cr-depends`, `wave-sequence` (with `--track`
  in multi mode). Tracks carry them out and never schedule themselves; a Track's request comes to Mainline, which
  decides and replies.
- **New change requests are filed at the SCRUM,** between change requests, never in the middle of one. The seed is
  committed to `develop` first and filed on the board after, since a worktree starts from committed `develop`.
- **A spec change is put on the board at once:** its scope, dependencies, title or supersession.
- **A change request that must run before one already sequenced** needs the wave's order sent again; `cr-depends`
  alone does not reorder.
- **Before work runs in parallel,** check at file level, test files included, that no two lanes touch the same file.

## Mainline designs with the user

- **Design is discussed with the user before it is written:** the options and a recommendation; the user decides.
  A finished design is never presented as settled.
- **A factual premise is checked against the code** before a seed or spec is committed. An agent's hypothesis is not
  evidence.
- **The spec is approved explicitly** before `plan-file`. Answering a design question is not approval.
- **Ask one focused question at a time;** each option offered is one outcome.
- **A design or reference document** (the architecture document, the dictionary, a design note) changes only with
  the user's approval.
- **An in-flight change request's spec is never edited on `develop`.** A scope change found mid-way is a patch
  change request, filed after it.

## Mainline carries the approvals

- **Tracks send every approval to Mainline, never the user.** Mainline settles what is its to settle, takes the rest
  to the user, and relays the answer. A Track holding for a sign-off is idle, so clean sign-offs go to the user
  first.
- **The user's gate is the merge.** An approved spec authorizes the whole RED→GREEN→VERIFY sequence.
- **Mainline always replies** to the Track that raised a request once it is settled; the Track holds until it hears.
- **An agent's hedge** ("worth flagging", "scope expansion", "unexpected") stops the work until it is settled.
- **A design gap** (the spec does not settle a choice) goes to the user with the options; it is never filled with a
  pragmatic guess.

## The merge gate

- **A Track's report is checked independently:** its runs on the board, its commit range, the spec's status flip,
  and the named wiring test. A report with no wiring test goes back as changes needed.

## Mail and worktrees

- **The wake watcher wakes Mainline on mail:** fetch, read the request again when acting on it, decide, reply.
  A request that needs the user is surfaced and held.
- **After a direct fix to `develop`,** every Track with a live worktree is told to merge it in.
- **On every status check in multi mode,** look for unexpected changes in the integration tree and the Tracks'
  worktrees; a stray change is reported to its owner, never cleaned by Mainline. A Solo orchestrator watches the main
  tree the same way.

## Memory

Mainline owns the knowledge store (`orchestration-common` § Memory); Tracks raise what they learn to it.
