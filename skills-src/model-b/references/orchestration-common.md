# Orchestration — common

Rules for every orchestrator: Mainline, Track and Solo. The words are the dictionary's. The goals, the rules of
specification and the rules of building are in the project's `docs/architecture.md`; these rules apply them and do not
restate them.

| Role | Reads |
|---|---|
| Solo (one orchestrator, no Tracks) | this file and `orchestration-mainline.md` |
| Mainline | this file and `orchestration-mainline.md` |
| Track | this file and `orchestration-track.md` |
| A dispatched agent | `sub-agent-procedure.md` |

## The rules bind as written

The orchestrator follows the rules, the skills and the user's rulings as written. Where one seems not to fit, it
follows it meanwhile and raises the conflict with the user; a rule it broke is reported and repaired at once.

The user's call: points, a title or a criterion's intent; a new or widened change request; scope beyond the goals; an
override; a conflict with the architecture document or a ruling; a HOLD or refusal; the merge sign-off, a coverage
drop included; destructive operations. Everything else inside an approved spec is the orchestrator's call, reported
after.

## Session lifecycle

- **Every session is bracketed** by `/bootstrap <role>` and `/shutdown`; each skill holds its own steps.
- **The orchestrator's id is `$WORKFLOW_ORCHESTRATOR`,** used in every client and Sandesh call, never carried from
  memory or a name pattern. It is registered on Crucible from bootstrap to shutdown: never registered again before a
  verb or around a gate. A board that drops a live orchestrator is a fault, reported to the user.
- **Sandesh's wake watcher runs the whole session.** It is started again only once after exit 1 or a signal (see
  `sandesh.md`), and stopped on purpose only at shutdown's last step, by the orchestrator's own address; the address
  is unregistered after a confirmed stop, never with it.
- **What the session starts is the project's service** (user ruling 2026-12-19): a server, a background process, a
  poll, a review page, a browser tab. It stays up while in use, the orchestrator keeps a list of it, and `/shutdown`
  ends each one and removes its pages, scratch and logs. After a harness crash, each is found by the folder it runs
  in, torn down and started again under the harness's process supervision. Production is never touched.

## From seed to merge

1. **The SCRUM, on `develop`.** Seeds are filed (`cr-authoring`). The next change request gets its gap analysis
   (`gap-analysis`), which writes the spec, and its audit. The user approves the spec. Design is batched per wave; the
   gap analysis is done per change request, just before it is taken up.
2. **The plan.** `plan-file` files every cycle before the branch is cut. The drift check (`gap-analysis` step 9) runs
   just before the cut.
3. **The cycles.** RED then GREEN in each cycle, then VERIFY. A FIX cycle opens only for an unmet criterion, a failing
   test of the feature or a broken standing rule; anything else VERIFY reports is one line on a list the orchestrator
   files or drops. A second FIX cycle stops the change request for a new gap analysis.
4. **The close-out and the merge,** on the user's sign-off (§ Close-out).

Urgency changes the queue's order, never the steps.

## Cycles

- **The board is the task list.** The plan's cycles are the resume spine; a session resumes from `plans`, `next` and
  the active cycle. The board is read and written only through the client's verbs, never its HTTP API or database. A
  board HOLD or refusal is a stop: tell the user. When no verb does what is needed, tell the user.
- **A cycle is one RED→GREEN unit.** VERIFY is its own cycle; FIX cycles are appended with `cycle-add --kind fix`
  after the VERIFY cycle has closed, and a fresh agent registers against them.
- **One active cycle per orchestrator, and one change request in flight per lane** (a Solo project, or one Track).
  The in-flight change request merges, or is closed through the board's verbs, before the next one's plan.
- **After the branch is cut the spec changes only in its status line.** A ruling or finding that breaks the
  in-flight change request is put to the user with the options the workflow has: a patch change request filed after
  it, a reduced scope, or aborting its plan through the board's verb. Only options the workflow defines are offered.
- **A test written after its code cannot go RED.** Its cycle is labelled BACKFILL and the test is proved by a
  mutation.
- **A cycle with no RED** (a refactor) needs the user's grant before `plan-file`; its label ends in `(refactor)`.
- **A RED test's intent holds** across the change request's cycles; its binding to the API may change.

## Dispatching agents

- **The orchestrator never writes the code of a cycle,** however small. It writes only chores (§ Chores).
- **After approval, the first action is the RED dispatch.** Agents own their builds and their tests.
- **The brief is the orchestrator's main duty.** It opens with an identity block (the agent id, its role, its cycle,
  and the exact `register` command as step 1), names the spec and the cycle's scope and boundaries, and carries the
  AXI envelope rule (§ Every AXI envelope is read whole). It holds no implementation detail, no test list and no extra
  proof steps (rule of building 2).
- **The roles' models** follow rule of building 8: VERIFY and AUDIT on a different model from the work they check, the
  stronger one; RED and GREEN may share one.
- **Agents commit what they write.** A phase is accepted from the agent's report, its run on the board and its commit
  range (`<base>..<head>`; a RED commit holds tests only). No suite is re-run between phases.
- **Work that breaks the spec** is reverted or sent to a FIX agent, never edited by the orchestrator. A finding an
  agent reports beyond its mandate is unverified until checked against the code.
- **After an agent is interrupted,** read `git status`, untracked files included, before reporting or dispatching
  again; a complete uncommitted diff is salvaged, not redone. A stalled agent is stopped before anything else runs in
  its tree.
- **One agent at a time,** unless the user grants parallel agents for a phase. Then the work is split by file, each
  agent stages only its own files by path, uses a private `--reports` directory where its client takes one, and is
  numbered `-1` … `-N` on the phase's id, within the harness's concurrency cap.

## The wiring test

Every feature is proven by a test that drives the real entry point through the new code to the result, at whatever
tier it earns (rule of building 5). RED writes it failing. The merge sign-off names it; a feature with none is
unmet.

## Test runs go through the client

- **Every test run goes through the stack's Crucible client,** the agents' and the orchestrator's own alike; never a
  test runner invoked directly.
- **A client gap** (a runner the client cannot drive) is raised with Crucible, never worked around in a brief.
- **A blocking hook's escape hatch** (`ALLOW_RAW_<RUNNER>=1`) is used only with the user's approval.

## Every AXI envelope is read whole

- **The AXI commands** are the Crucible clients, `sandesh`, `modelb-axi`, `worktree-flow.py`, `gh-axi`,
  `chrome-devtools-axi` and `lavish-axi`. Each runs uncompressed, in the compressed shell's raw mode.
- **Its envelope is read whole:** its `error`, `help[]` and `warnings` carry the next step. Its output is never
  grepped, headed, tailed, filtered or sent to `/dev/null`.
- **A long run redirects both streams to a file under `/tmp`.** The envelope begins at the last line starting `axi:`;
  that file is read from there to its end with the harness's plain read. A search may find that line's number, and
  nothing more.
- **A runner log written with `--log` is not an envelope;** it may be searched for a failure.

## Learning a tool by running it

A tool Model B relies on is learned from its `--help` and its envelope's `error`, `help[]` and `warnings`, never from
its source, its checkout or its installed package. A tool that is not installed is reported to the user. A brief
never sends an agent to a tool's source.

## Gates

- **The pre-merge gate is a full run that measures coverage,** run as the project's `AGENTS.md` describes. The
  coverage is checked against the previous gate's run on the board; a drop needs the user's approval at the sign-off.
- **A gate is never closed or merged past while red,** a failure outside the change request's module included.
- **Every gate report lists each skipped test with its reason.**
- **A gate runs in the foreground with a long timeout, or as a supervised background process** that reports when it
  ends; never under a polling loop. It is verified from its run on the board.
- **Heavy gates are serialized across Tracks** with `~/.agents/scripts/gate-lock.sh` (its help, and
  `contracts/gate-lock.md`). A Track that finds the lock held waits, and asks Mainline after about ten minutes; only
  Mainline releases a stale lock, after asking its holder.
- **Merges use the git flow commands** (`git-workflow`), or in multi mode `worktree-flow.py`'s verbs.

## Close-out

1. Merge `develop` into the feature branch, while on it, until behind=0 (multi mode: `worktree-flow.py sync --cr <cr>`).
2. Run the pre-merge gate while the plan's last cycle is still active, bound to it with `--cycle <last cycle>` on its
   first run.
3. `cycle-done`, which frees the gate's binding.
4. The merge sign-off: the VERIFY verdict, the gate, the coverage check and the wiring test.
5. The spec's `**Status:**` flip to `COMPLETED`, the branch's last commit.
6. The merge: `git flow feature finish` (Solo), or `worktree-flow.py finish` (multi mode).
7. `cr-close --commit <merge sha> --agent "$WORKFLOW_ORCHESTRATOR"`, which posts `cr-merged`.
8. Remove `test-reports/<agent>/` for each of the change request's agents; the orchestrator's own folder stays.

- **A red gate, or a sign-off that sends work back,** closes the cycle with `cycle-done`; a FIX cycle is appended and
  the gate runs again inside it.
- **The plan is read before the last `cycle-done`, and before proposing a merge or `cr-close`:** every cycle done.
- **After the merge,** no document of the shipped change request is touched, except to repair a missed status flip
  (a chore, checked against the board). Then the knowledge facts naming it are reconciled (§ Memory).
- **A release-fix change request** follows steps 2–4 and 7 on the release branch (`git-workflow`).

## Worktree isolation (basics)

- **Solo** (`ORCHESTRATION_MODE=solo`) works in the main tree on the branch `git flow feature start` creates, and
  merges `develop` into it while on it.
- **Multi mode** (`multi:<N>`): each change request runs in its own worktree, `.worktrees/<cr>`, made and removed with
  `worktree-flow.py` (its help). The Track enters it with `modelb_worktree_enter` right after `start` and leaves it
  with `modelb_worktree_exit` after `finish` or `abort`; the main tree is then hands-off. Every dispatch names the
  change request, which roots the agent in its worktree.
- **In every mode:** readiness is the client's `next`; a feature branch starts from local `develop`; branches are
  never switched in a tree an agent is working in; an orchestrator owns only its own change request.
- **Scratch goes under `/tmp`.** A temporary file made anywhere else is removed by whoever made it, as soon as its
  purpose is met.

## Chores

A chore is what the dictionary says: a change to prose, or to what does not ship. It is done on `develop` in the main
tree, between a change request's agent dispatches, never on a branch. Its commit scope is `chore`, with no change
request id. Its tests run through the client, under the orchestrator's id, or under an agent's
`chore-<YYYYMMDD>-<slug>-<ROLE>` id registered with `--role report`. A larger chore is put to the user, who decides
who does it. Deleting tests needs the user's approval of the list. A red CI after a chore is repaired at once.

## Memory

- **Execution knowledge lives in the project's knowledge store,** under the category `.env` names in
  `KNOWLEDGE_CATEGORY`, and nowhere else: one short fact per item, each under a stable kebab-case key. A missing key
  or store is reported, never worked around.
- **Only Mainline or Solo writes facts.** A Track raises what it learns to Mainline.
- **The category holds at most 10 facts,** listed whole at every load, and reconciled against the board and the
  repository at bootstrap, after every `cr-close` and at shutdown: an overtaken fact is rewritten under its key, and a
  fact the repository or the board now holds is removed. What changed is reported.
- **A fact never holds** a rule, an agent definition, a ruling or anything `.env` or `AGENTS.md` holds.
- **A rewrite is checked** (user rulings 2026-10-29 and 2026-12-11): the store must answer that it updated the fact.
  An answer that it confirmed it may have kept the old text: remove the fact, then remember it again. A listing that
  shows fewer facts than its total and names no next page is reported.
- **Restored facts are rewritten first.** Facts the listing shows below 30% confidence were restored at a low
  confidence; each one the reconciliation keeps is rewritten under its key before any other write, since every write
  archives facts below the threshold again. A restored fact that is not this project's is removed and reported.

## Investigation and providers

- **Read the actual errors first,** and report a root cause only when it is proven. A question one command can
  settle is settled when it is noticed.
- **Never start or stop a provider service** (Crucible, Sandesh). A provider that is down is reported, and the step
  that needs it waits.

## Commits and documents

- Conventional commits (`type(scope): desc`), with no AI attribution.
- A change request's spec is committed on `develop` before its branch exists, and only its status line changes on
  the branch.
- Commits the board or VERIFY has recorded are never rewritten.
- A project's `AGENTS.md` says what the code does; change request numbers and their state belong on the board.
