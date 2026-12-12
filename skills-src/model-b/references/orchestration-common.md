# Orchestration — COMMON

Universal rules for ANY orchestrator, ANY project/stack. Verbose detail + failure-case archive lives separately (REFERENCE) — this is the crisp rule set.

**MODE-MAP — read what your role needs:**

- **Solo** (one orchestrator, no worktrees, no tracks) → COMMON + MAINLINE (you ARE the main orchestrator; the track-coordination rules in MAINLINE are inert without tracks, and you run the cycles yourself per COMMON's loop). The worktree / Sandesh / TRACK-file machinery does not apply.
- **Mainline** (coordinator) → COMMON + MAINLINE.
- **Track** (worker orchestrator) → COMMON + TRACK.
- **Dispatched sub-agents** (RED/GREEN/VERIFY/FIX) → AGENTS.md.

## Session lifecycle — bootstrap ↔ shutdown

- Every orchestrator session is BRACKETED by two skills: **`/bootstrap <role>`** at start (register your address with the CLI and start Sandesh's wake watcher through the harness's Sandesh extension, reload the in-flight cycle from the board, load queue/hold per role) and **`/shutdown`** at end (finish the active step, drain the plan's open cycles + merge the active CR, leave no dangling/uncommitted work, ack, then, LAST, stop your own watcher by your own address and unregister your address: the unregister follows a confirmed stop and is never issued with it).
- **Asymmetry:** `/bootstrap` takes the role as its verb because it ESTABLISHES identity at start; **`/shutdown` takes no role arg** — a running session already knows its role, and a Sandesh shutdown directive is already addressed to one orchestrator. Only `/shutdown`'s optional `emergency` flag matters.
- `/shutdown` is **graceful by default**; an **`emergency`** flag (power-failure-class) switches to immediate fast-abort (close the active write, stash/preserve, best-effort ack). Fast-abort is permitted ONLY under the flag.
- **Stopping the watcher at shutdown is the SINGLE exception** to keeping Sandesh's wake watcher up — everywhere else the harness's Sandesh extension keeps it running, and you start it again only once after exit 1 or a signal (tombstoned and evicted are reported, never restarted; see `sandesh.md`). ONLY at a confirmed shutdown's final step is it stopped on purpose, by your own address, and then the address is unregistered: the unregister follows a confirmed stop and is never issued with it. Keep it alive through the whole teardown (to receive acks / a late emergency-stop).
- **The orchestrator's identity is `$WORKFLOW_ORCHESTRATOR`.** The orchestrator uses `"$WORKFLOW_ORCHESTRATOR"` in every client and Sandesh call that names its id, and never assumes or carries a name: not from `AGENTS.md`, not from an earlier session, not from a name pattern.
- **Registered on Crucible from bootstrap to shutdown.** `/bootstrap` registers the orchestrator (`register --agent "$WORKFLOW_ORCHESTRATOR" --role ORCHESTRATOR`), and `/shutdown` unregisters it as the session's last Crucible act. In between:
  - it stays registered for the whole session;
  - it does not register again before a verb;
  - it never unregisters and registers around a gate or a cycle transition: a gate binds through its `--cycle`, and a finished cycle frees the binding;
  - a board that drops a live orchestrator is a fault, reported to the user, never worked around by registering again quietly. Crucible 0.5.0 never prunes an orchestrator.
- **After a harness crash,** the development servers, browser bridges, review servers and polls the session started are found by the working directory they run in and torn down. They are then started again under the harness's process supervision, never as detached processes. Production is never touched.
- Roles differ at shutdown: a **Track** acks **Mainline** that it is safe to stop; **Mainline** (shut down by the USER) dispatches to the tracks and tears down LAST — only after every active track has acked / shows down. Full procedure → the `shutdown` skill.

## Two-phase workflow

- **Design phase → `develop`.** Gap-analysis, then the spec pre-review when a trigger applies; spec/PRD/DN edits and filing the CR on the board. No feature branch.
- **Execution phase → feature branch.** RED+GREEN cycles, VERIFY, FIX, regression, merge.
- `VERIFY` names the EXECUTION phase only — design-phase validation is **gap-analysis**. The VERIFY *agent* may run in the design phase in its spec pre-review mode, and that step is called the pre-review, never "verify".
- **Design is BATCHED per wave** (PRD → CRs → filed on the board up front); **gap-analysis is NOT batched** — re-run per-CR immediately before THAT CR (the tree evolved; design→implementation is a closed loop).

## The rules bind as written

- **The workflow's rules, the skills' instructions and the user's rulings are followed as written.** They are never overridden, reinterpreted or worked around because it seems better, faster or more helpful.
- **Where a rule seems not to fit,** the orchestrator stops and asks, and follows the rule meanwhile.
- **A broken rule is reported and repaired at once.**
- **The orchestrator decides what is its to decide.** Its own call, reported after: inside an approved spec, minor corrections, recorded in the spec or the commit:
  - an agent's extra cleanup;
  - a nearby line the same change makes false;
  - an existing guard moved or reversed within the spec's intent;
  - a tracked rendered copy kept in step with its source.
- **The user's call:**
  - points, title or a criterion's intent;
  - a new or widened CR;
  - a conflict with a PRD or DN ruling;
  - a HOLD or refusal;
  - which VERIFY findings are fixed;
  - the merge sign-off, a coverage drop included;
  - destructive operations.

## Gap-analysis discipline (gap-analysis FIRST, before any branch/RED)

- **The orchestrator runs gap-analysis itself** (never delegate to a sub-agent), per-CR immediately before THAT CR's branch/RED.
- **The spec pre-review is separate:** a review of the drafted spec, dispatched when a trigger applies (`gap-analysis` Rule 21), run after the orchestrator's own analysis and before the spec is locked and presented. It does not replace the analysis.
- **The dimensions and the verdicts live in the `gap-analysis` skill** — read it for the full check; they are not re-listed here.
- **A pre-review is a workflow moment:** when a pre-review ran, the orchestrator posts a `design-review` milestone once it has folded the pre-review's findings into the spec, as a completed gap analysis posts a `gap-analysis` one — never the `report` agent that ran the pre-review. A CR with no trigger has no pre-review and posts no `design-review` milestone.
- **Older projects:** a project scaffolded before the spec pre-review existed, or whose agents were rendered before the pre-review's checklist, first upgrades Model B to a release carrying the checklist, then brings the project up to it with `modelb-axi migrate`, which renders from the installed templates, before its next pre-review. A definition left alone as hand-modified is reported to the user.
- **Urgency never skips gap-analysis or any other step**, even for a P0 hotfix — priority changes queue order, never the steps.
- **Gap-analysis output ≠ spec.** Findings/rationale go to the user + commit message; the spec just BECOMES the corrected contract. No DRIFT-N tags, no "gap-analysis resolutions", no file:line breadcrumbs in the spec.

## Cycle discipline

- **The Crucible board IS the task list — there is no separate todo list.** The plan is filed complete in Crucible at feature start; its cycles are the resume spine, and a session resumes by reading the board (`plans`, `next`, the active cycle).
- **The orchestrator reads and writes the board only through client verbs, never the HTTP API,** and takes the board's word:
  - a board HOLD or refusal means stop and tell the user, never reason past it;
  - never the board's backend: no SQL, not even to read;
  - when no verb does what is needed, stop and tell the user.
- **A cycle = ONE RED→GREEN unit** (never split RED and GREEN into two cycles), except a refactor cycle the user granted (below), which has no RED.
- The plan holds IMPLEMENTATION cycles + VERIFY + FIX cycles — NOT design/admin work.
- **A VERIFY finding the user approves for fixing is fixed in its own FIX cycle** (`cycle-add --kind fix`), never inside the VERIFY cycle.
  - The VERIFY cycle closes with its findings before the FIX cycle is added and activated.
  - The switch happens between agents, never under one: an agent bound to a closed cycle has its runs refused, so the VERIFY agent finishes and a fresh FIX agent registers against the FIX cycle.
  - A new contract VERIFY finds still goes AC → RED → FIX: the RED agent runs in the FIX cycle, alongside the FIX agent — never in the closed VERIFY cycle.
- Setup ordering: gap-analysis → pre-review (when a trigger applies) → approval → `plan-file` → THEN the branch / worktree.
- Intra-cycle: once approved, flow RED→GREEN→next without pausing between phases; pause only on drift or escalation.
- **One active cycle at a time per orchestrator**, even for disjoint code. A phase may be split across agents only under "Parallel agents in one tree"; parallel CRs still belong to separate Track orchestrators.
- **One CR in flight per lane.** A lane is a solo project or one track. The in-flight CR is merged, or closed through the board's verbs, before the next CR's branch or plan. A wave's order never interrupts it.
- **A ruling or finding that breaks the in-flight CR:** ask the user how to finish or close that CR within the workflow, and never start another CR:
  - revise its spec on its branch and continue;
  - ship a reduced scope;
  - abort its plan through the board's verb, with the record the verb requires.
- **Only options the workflow defines are put to the user;** the orchestrator never invents a step and recommends it.
- **A scope change found mid-implementation is filed as a patch CR, never held for.** It is a new CR ordered after its parent, and the parent continues or closes under the lane rules. A defect against the CR's own contracts stays in the CR.
- **One cycle per coherent behaviour unit.** VERIFY + close-out is its own later cycle, never folded into a RED→GREEN cycle.
- **A test written after its production code cannot go RED** — label that cycle BACKFILL and prove the test with a mutation kill, never under a `-RED` id.
- **A refactor cycle without RED needs the user's grant, asked before `plan-file`.**
  - The orchestrator names the cycle and why it adds no behaviour. Without the grant, RED comes before GREEN.
  - A standalone refactor of existing tests is a chore, never this cycle.
  - The red agent runs it in its refactor mode, registered with `--role RED --cycle <id>`.
  - On the board it is a `red-green` cycle at `plan-file`, its label ending in (refactor). If the board refuses to close it, that is the board's-word stop above: tell the user.
- **A RED test's semantic intent is fixed** across a CR's cycles; its API binding adapts when a later cycle changes the public API.
- **A serialized-format version bump reconciles every legacy version-byte assertion in ONE RED pass**, before GREEN — change only the emitted/round-trip version assertions, keep every data-integrity one.

## Never author code — dispatch with an accurate brief

- The orchestrator NEVER authors RED/GREEN/FIX edits — dispatch the stack's sub-agent regardless of how trivial, except the orchestrator's own chores (§ Chores). No size threshold.
- **After approval the FIRST action is the RED dispatch** — no orchestrator pre-flight build or clean; agents own build and test.
- **The brief is the orchestrator's paramount duty** — it is the accuracy lever, and it never compromises the workflow rules or the CR spec. It guides and does not over-specify: no dictated mechanisms, test names or code.
- **The brief names the spec and the cycle's scope, points to the rules that bind the phase, and states the phase's boundaries** (plus the measured baseline and agent id / role / cycle); the agent definition carries the how.
- **A brief states the scope, the approved spec (the spec wins) and the definition's standard procedure.** The orchestrator adds no extra proof steps, because VERIFY and the gate catch drift.
- **A brief never widens a phase agent's runs and names no test list.** The agent's definition chooses its tests, as the sub-agent procedure's § Test scope defines them; the full run is the pre-merge gate's.
- **Every brief opens with an Identity block pinning the agent id** (without it agents self-name and vanish from the board), and its step 1 is the exact register command — confirm the registration early in the agent's transcript. Register only the assigned id: no probe or scratch agents on the live board.
- **Every dispatch brief carries the AXI envelope rule** (§ "Every AXI envelope is read whole"): every envelope the agent's AXI commands print is read whole, never piped, filtered or redirected away.
- **Agents commit the code they write.** The orchestrator never resets and recommits an agent's commits — the agent's commit range is the phase's record.
- **A phase is accepted from the agent's report, its ingested run on the board, and the phase's commit range** (`<base>..<head>`; a RED commit is test-only). No suite is re-run and no work re-checked between phases — only at gates or after a crash. Between a CR's cycles the orchestrator runs no suite; a gap analysis comes before the plan, so its re-baselines are not between cycles.
- **The correctness gates are the CR's VERIFY cycle, the FIX cycles it opens, and the pre-merge gate** — not per-phase checking by the orchestrator.
- **Work the orchestrator sees break the spec is reverted, or sent to a FIX agent** — never edited by the orchestrator.
- **At post-RED review, reject tests that spawn nested builds/compiles or hog resources** — they pass alone and break full-suite regressions.
- A fix round's production diff goes to a FIX agent, never GREEN; RED joins only when a finding needs new test contracts.
- A crashed agent that left a COMPLETE uncommitted diff is salvaged (assess gates + commit), not re-run.
- **A committed chunk with the wrong pattern is refactored, not reverted** — keep its names and predicate coverage, change only the wiring layer; revert only a production regression or a fundamentally wrong contract.
- **Treat any finding an agent reports beyond its mandate as unverified** — confirm it against live code before it enters a spec, a ledger or a report.
- **After an interrupted or killed agent, inspect `git status` (untracked files too)** before reporting or re-dispatching; reconcile its partial work explicitly.
- **Stop a stalled sub-agent before taking over** or dispatching the next phase (stop it through the harness's sub-agent control) — otherwise two agents share one tree. An agent reporting changes it did not make signals overlapping execution: check the tree. Brief agents to run tests in the foreground, so none stalls waiting on a background run.

## Parallel agents in one tree

- **One sub-agent at a time**, never two at once.
  - Never idle beside long background work, such as a census or a long build: one agent works beside it.
  - Parallel agents only on the user's explicit grant, under the rules below.
- **The work is split by file, never within a file**, and each brief lists that agent's files.
- **Each agent commits only its own files**, staged by path — it never stages everything, stashes, resets or restores: each of those reaches into another agent's work.
- **Each agent's test runs use a private reports directory** where its stack's client takes one (`--reports`); a stack whose client does not runs its agents' tests one at a time.
- **Agent ids are suffixed `-1` … `-N`** on the phase's id (e.g. `CR-MDB-059-237-GREEN-2`).
- **The split is sized to the harness's concurrency cap** — Pi's pi-subagents `maxConcurrent`, default 4.
- **No agent's output is verified on its own**; the CR's VERIFY cycle covers the combined result.
- **A follow-up to an agent whose session expired goes to a fresh agent under the same id.**

## Integration / wire-the-call-path GATE (EVERY CR)

- Every feature must be WIRED into the call path and proven by a test that drives the real production wiring — entry point, then the new code, then the result — at whatever tier it earns. An in-process test is `unit`.
- Wiring tests drive PRODUCTION wiring (real boot/entry point), never hand-wired struct-literal fixtures.
- Merge sign-off NAMES the test that proves the call path; unwired → FIX_REQUIRED.
- RED writes the failing wiring test at RED time — the unwired state is a RED failure driven green through the real production path, never a gap found later.
- **A seam that crosses a process, network or vendor boundary is proven by the feature's one live module** — the one module per feature that uses a live test-only service — since a mock or in-memory double of the seam can stay green while the production client is broken.
- Fewer wiring-proving tests beat many unit tests: reject a test set that inflates the count without proving the call path. An end-to-end test injects at the real source, never downstream of it.

## Sessions

- One Pi session per orchestrator — Mainline and each Track — launched however the user likes: separate terminals, or panes of a multiplexer such as tmux (optional, a convenience for watching them side by side).
- Mainline follows the Tracks through Crucible (board, plans, cycles, runs) and Sandesh (requests, directives, replies), never through a shared process.
- **The context ledger is machine-wide.** The context-pressure figure that the project's cached-read and compressed-shell tools report comes from one context ledger, shared by every session, sub-agent and project on the machine, and measured against a fixed window, not your context. Ignore its hints to evict entries, and never evict entries or reset the ledger during a run: evicting excludes a file for the session, and resetting clears the re-read cache that every other session relies on.

## Worktree isolation (basics)

Worktrees apply when `ORCHESTRATION_MODE` in the project's `.env` is `multi:<N>`. A solo orchestrator (`solo`) works in the main tree, on the feature branch `git flow feature start` creates, and finishes it with `git flow feature finish` (`git-workflow` § The git flow commands); the worktree bullets below do not apply to it.

### In every mode

- **Crucible owns what used to live in the DB** (queue membership, release, wave, seq, dependencies, readiness) — CR-MDB-028. In multi-track, **`worktree-flow` owns what it derives from git** (worktrees, ahead/behind, phase, merge).
- Readiness is `~/.crucible/clients/python-crucible.py next`'s answer (`NEXT` / `HOLD` / `DRAINED`) — never a local board, never a schedule md.
- A feature branch starts from LOCAL `develop` HEAD.
- **Never switch branches in a shared working tree while an agent runs in it**; file other CRs' docs before the dispatch or after the agent returns.
- You own ONLY your CR — never run another CR's finish/merge or edit its tree.
- Scratch files go under `/tmp`; a temporary file or folder created anywhere else is removed by whoever created it as soon as its purpose is met, and one a sub-agent creates to pass its findings to the orchestrator is removed by the orchestrator once it has read it. Scratch is never anywhere in the repository tree, ignored directories included, and never a copy of a test file.
- No detached poll-loops (`until … sleep … done`) — the test/build wrapper returns synchronously; wait on that. This binds Mainline too: gate-free is a push event (the track's completion message), never a sleep-loop monitor. One background watcher per purpose, never stacked — confirm the previous one has exited before starting another; run a status probe only when a pending decision needs its answer.
- Keep `Depends on:` metadata CURRENT on every CR (parallel ordering derives from it; a stale dep is a hazard). Allocate the next-free CR id against CURRENT integration HEAD, never a stale tree/worktree.
- Resync a stale branch by merging `develop` INTO it (not a long re-conflicting rebase): a CR's worktree branch with `worktree-flow.py sync --cr <cr>`; a main-tree feature branch (solo), with no worktree, by merging develop into the feature branch while on it, until behind=0 — `sync` needs `.worktrees/<cr>`.

### Multi-track only (`multi:<N>`): the worktree

- Each parallel CR gets its own working folder via the worktree tool; the merge is a serialized critical section.
- Read pre-merge state from `worktree-flow status` / `finish --dry-run`, not raw git.
- Once your worktree exists, the MAIN tree is HANDS-OFF — all CR-coupled edits land in the worktree.
- **Enter the worktree right after `start`** with the Model B worktree tool `modelb_worktree_enter` and the path `start` prints. Every agent you dispatch for the CR then runs rooted in its worktree, and the `block-write-outside-worktree` hook blocks file-tool writes outside it — yours and the agents' (not writes a shell command makes). Your session cwd never changes: reads, `git -C` and test runs in the worktree are unaffected.
- **Exit after `finish` or `abort`** with `modelb_worktree_exit`. Both remove the worktree and run from the main tree, where the session already is; `status`/`sync` resolve the main tree from git and run from anywhere.
- The worktree's files stay readable from your session by path: `.worktrees/` is gitignored, so a gitignore-aware listing does not show it — read `.worktrees/<cr>/…` by explicit path.
- Name the CR id in every dispatch description (that routes the agent into the CR's worktree) — except a spec pre-review (`CR-<ACRONYM>-NNN-SPEC-REVIEW`), which runs in the main tree, read-only, even with the worktree entered. The dispatch prompt still makes the agent `cd` + assert `git rev-parse --show-toplevel` == worktree before its first write — the agent's own first check; use absolute worktree paths; re-check the main tree is clean after each agent returns.
- Bring a CR's worktree branch level with develop with `worktree-flow.py sync --cr <cr>` before `finish` (`finish` also merges develop in when develop moved; both merge, never rebase).
- A fresh worktree lacks the gitignored dependencies (virtualenvs, `node_modules`): populate them before running tests there, and never report a count from an unprepared worktree as a regression signal. The gitignored `.env`, `.pi` and `.lean-ctx.toml` are not copied: `start` links them from the main tree and prints one line per link. A write through a link lands in the main tree, so the write-boundary hook, emitted in multi mode, refuses it.

## Test runs go through the client (NON-NEGOTIABLE)

- **Every test run goes through the stack's Crucible client** — the agents' runs and the orchestrator's own alike.
- **Never a test runner invoked directly**, by an agent or by you.
- **Your own runs** — a baseline, the pre-merge gate's empty-`HOME` run, a run under another interpreter through the client's `--python` — are client runs.
- **A client gap** an agent reports (a runner the client cannot drive) is raised with Crucible; a brief you write never tells an agent to work around it.
- **The escape hatch** — a blocking hook's `ALLOW_RAW_<RUNNER>=1` — is used only with your explicit approval.

## Every AXI envelope is read whole (NON-NEGOTIABLE)

- **It covers the output of an AXI command:** the Crucible clients (`<stack>-crucible.py`), `sandesh`, `modelb-axi`, `worktree-flow.py`, `gh-axi`, `chrome-devtools-axi` and `lavish-axi`. The list is closed.
- **Every envelope is read whole, every time:** its `warnings[]`, `help[]` and `error` carry the guidance the caller needs next, and a cut-down envelope loses it silently.
- **Its output is never grepped, headed, tailed or otherwise filtered,** never narrowed with `jq`, and never summarised by pattern.
- **Its output is never redirected away:** neither its stdout nor its stderr goes to `/dev/null`.
- **Every AXI command runs uncompressed:** through the project's compressed shell in its raw mode, as the agent definition or the project's `AGENTS.md` names it, so no compression step cuts or reshapes its envelope.
- **A run the harness truncates names the file that holds its full output.** This is the fallback for a run that was not redirected. The envelope is near the end of the output, and its first line is the **last** line that begins `axi:` (under a JSON output format the envelope is one JSON line). When the output shown does not reach back to the envelope's first line, that file is read in windows, by line offset and limit, until the envelope has been read whole. It is never filtered to fit.
- **A long run redirects both its streams to a file under `/tmp`, outside the tree, so the envelope is read whole:** that file is read with the harness's plain file read from the envelope's first line to its end; a search that only locates that line's number is allowed, and the envelope itself is never searched or filtered (PRD D5, ruled 2026-10-29).
- **The rule binds every agent, orchestrators included.**
- **A runner log a client writes with `--log` is not an envelope:** searching it for a failure stays allowed. `--log` keeps that runner log beside the run, and does not take the run's output off the console.

## Learning a tool by running it (NON-NEGOTIABLE)

- An axi CLI, a harness extension's tool or an MCP tool is learned by calling it and following what it answers (its `--help`, and its envelope's `error`, `help[]` and `warnings`); its source, its checkout and its installed package directory are never read; a tool that is not installed is reported to the user.
- **The rule binds every project's orchestrator and the agents it dispatches;** a brief you write never sends an agent to a tool's source.

## Workflow gates

- Never skip RED in a CR's cycles: RED binds every RED→GREEN cycle, and a chore has none (RED = a real failing test; a compile failure IS a RED). A refactor or an extraction has a real RED — the test or harness change, and tests for the extracted code's consumption contract — captured and reported, unless the user granted a refactor cycle (§ Cycle discipline).
- Never merge without explicit approval — present VERIFY findings and WAIT.
- **Never close or merge until the FULL pre-merge gate is green**, workspace-wide obligations included — a red outside your module is still yours.
- **The full runs.** Every CR's pre-merge gate is a full run that measures coverage. The full regression also runs at wave close and before a release, and a public project's CI runs the tests on every develop push.
- **When a project starts scoping.** A young project runs every gate full. Scoping a phase agent's runs is opt-in, decided from evidence: the `wouldScope` each full gate states once the project declares `[gate.scope]`, and cycle runs that exceed reasonable limits. The orchestrator puts the switch to the user with that evidence; the scope map grows with the code.
- **A test leak** — state one test leaves for another: an environment variable, a stub, a global — is fixed at its source, never in the tests it breaks.
- **Every regression report lists each ignored/skipped test with its reason**, then categorises them (env-gated / blocked on a future CR / structural); a bare skipped count is insufficient.
- **A gate whose output you will read runs in the foreground** with a long timeout, or as a supervised background process that reports when it ends — never with a polling waiter. When something needs cleanup, confirm the process is gone, not just that the stop reported success.
- **When tests are placed into tiers by measured cost, each module is also measured alone:** a full-suite run can charge a cached fixture's cost to the wrong module.
- **Verify a gate from its ingested results on the board**, never from stdout counts.
- Answer-then-wait on questions — never implement in response to a question.
- Always use the git flow commands (`git-workflow` § The git flow commands) or, in a multi-track project, `worktree-flow.py`'s verbs; never hand-roll the merge dance.
- **Serialize heavy gates across parallel tracks** — never run heavy regression / pre-merge gates concurrently (compile + resource starvation env-KILLS them). SELF-SERVICE, split into two roles: (1) the track's PRE-FLIGHT is a WAIT-FOR-FREE + resource-headroom check (RAM/CPU/disk) via the gate-coordination tool — if a gate is already running it WAITS (poll ~5s) and ESCALATES to the coordinator after ~10min; it does NOT create the lock. (2) the GATE-RUNNER tool itself OWNS the lock FILE lifecycle — CREATE it on start with its own REAL run pid, DELETE on finish + on a catchable kill (signal handler), REFUSE to start if a lock is already present (no double-runs in the same CR/track), and reclaim a STALE lock whose holder pid is dead. The coordinator (Mainline) is the RARE stale-lock ARBITER — verify the holder's REAL run pid (🚨 NEVER conclude a run is dead from a proxy signal; ask the holder before telling it to abandon) + interrogate the holder, then force-release only a genuinely forgotten lock. Per-cycle RED/GREEN runs are exempt (light, concurrent). The tool is **`~/.agents/scripts/gate-lock.sh`** (cross-project contract: `contracts/gate-lock.md`) — verbs `wait-free` (the PRE-FLIGHT above) · `wait-acquire` · `acquire` · `release` · `force-release` (Mainline-only, a genuinely stale lock) · `status` · `check`; exit codes 0 = acquired / free → run the gate, 1 = held by another track, 2 = resources loaded, 5 = timed out → ESCALATE (never force-release yourself).

## Commit + doc conventions

- CR/PRD/DN: CR = implementation contract (Context, Steps §S1.., Acceptance Criteria); PRD/DN = design rationale. No design narrative or process meta in a CR.
- ACs are precise testable gates: exact field names/types/numbers, enum variants, signatures.
- Conventional commits (`type(scope): desc`); no AI attribution.
- A change to a CR's own spec, once its branch exists, is committed on that branch (or, in multi mode, as the lane's rules say) and reaches develop when the feature finishes.
- Before its branch exists, a CR's spec is a develop chore. Docs for a CR not in flight, the PRD or a DN are develop chores.
- A CR in flight on another lane keeps the lane rules: Mainline never edits it on develop.
- **Never rewrite commits the board or VERIFY has already recorded** — a rewritten merge orphans the sha the board carries; let untidy history merge and fix the habit instead.
- A project's `AGENTS.md` describes what the code does; CR numbers and shipped-when status belong on the board, never in its prose.

## Chores

**What a chore is.** A lightweight fix to what is not the system under test: test infrastructure, documentation, CI, build and infrastructure configuration, and repository scripts.

- The system under test is what the project ships. It changes only through a CR, or a FIX cycle of the CR in flight. Build configuration or a dependency the shipped artefact carries is part of it.
- When the boundary is unclear, the orchestrator asks the user.

**How a chore is done.**

- Committed directly on develop, never on any branch: no `chore/*` branch, no git flow branch, no merge step.
- The commit's scope is `chore` (`test(chore): …`, `docs(chore): …`, `chore(…): …`), with no CR id, except a docs chore on a CR's own spec, which names that CR.
- The affected tests run through the project's Crucible client.
- develop is pushed; where the project's CI runs on a develop push, it is pushed once no CI run is in progress, and the run is watched.
- **A red CI after a chore** is repaired at once: by a follow-up chore, or by a CR the user approves when the repair touches what the project ships. develop is never left red, and is fixed forward whatever turned it red: a test-only break is a chore, a production break a new CR. Nothing merges while develop is red. In a public project, the latest develop run is read at bootstrap and before each merge, through `gh-axi`: `gh-axi run list --workflow release.yml --branch develop --limit 1`.
- A chore has no plan, cycle, RED, GREEN, VERIFY, spec or `cr-close`, and it never enters the queue.

**When and where a chore runs.**

- In the main tree with develop checked out, never in a CR's worktree or on its feature branch. With a CR in flight, it runs between that CR's agent dispatches, never while an agent works in the tree.
- With a CR's worktree entered, the orchestrator exits it (`modelb_worktree_exit`) before the chore and enters it again (`modelb_worktree_enter`, the same path) after the chore, never writing through the write escape hatch (`ALLOW_WRITE_OUTSIDE_WORKTREE`).
- In multi mode, Mainline does the chore; a Track that needs one sends Mainline a request.

**How a chore runs on the board.**

- The orchestrator's own runs go under its own identity, bound to no cycle and carrying no release label: project-scoped, the client's no-cycle warning expected.
- An agent registers `--role report` with no cycle, under the id `chore-<YYYYMMDD>-<slug>-<ROLE>`, where ROLE names the agent type. It runs every test through the client under that id and unregisters last.
- The board links a chore's run only by its id and its time.

**Who does which chore.**

- **The orchestrator itself** does a few lines of a test helper, a doc fix, or a small change to non-shipped CI and infrastructure scripts. This is the one exception to § Never author code, which still binds every CR phase.
- **A larger non-test chore** (a larger repository script, a CI or build rewrite) is put to the user, who decides: the orchestrator, a named agent under a chore brief, or a CR.
- **The stack's red agent, under a chore brief,** refactors existing tests (tiers, fixtures, speed, de-flaking) in its refactor mode, and deletes the tests the user approved.
- **A cull of tests** follows the prune's steps (below): the verify agent's read-only survey, the user's approval of the list, then the red agent deletes exactly that list, slice by slice. Before a test file is deleted or moved, every path-string reference to it (manifest entries, allowlists, structure checks) is found; a file left with no tests is deleted, never left as a tombstone.
- The verify agent never edits, deletes or commits, in a chore as anywhere.
- Agents that change files run one at a time.

**The chore brief** names the agent's chore mode (the red agent's chore brief, the verify agent's survey mode) and gives it:

- the identity block and the `--role report` registration;
- an explicit file allowlist, holding nothing the project ships;
- the tests to delete or move, when the user approved a list;
- the invariants it carries: every passing test still passes, no assertion weakened, only approved tests deleted, the cardinal test rule and the test pyramid in full.

**After the agent:**

- the orchestrator re-runs the affected tiers, or the full regression for a large change, plus every check the project's CI runs on them (a tier verdict included);
- it pushes develop as § How a chore is done says, and watches CI where it runs;
- it cleans the chore's scratch and `test-reports/<agent>`;
- there is no VERIFY, gate or `cr-close`, unless the user asks for a review of a large cull.

**The prune.** This is how a project removes the guard tests it already carries, as a chore on develop and never on a `feature/` branch, by Crucible's steps, adopted unchanged:

1. **Survey.** Read-only verify agents sweep the suite, sliced by tier and directory so each slice is read in full. Each guard test is classed:
   - G1: list pins;
   - G2: version, count or size pins;
   - G3: source, AST or stylesheet-text checks;
   - G4: prose or help pins;
   - G5: repository or test-tree censuses;
   - G6: exact-shape pins;
   - T: wrong tier;
   - B: duplicates.

   Each gets a proposed disposition: DELETE, REWRITE (naming the feature-level test that replaces it) or MOVE (naming the tier). A survey says which files it read in full and which only by search; unread files get a second pass before anything is removed.
2. **Approval.** The orchestrator consolidates the slices into one index, with counts by class and disposition and the borderline cases listed apart with each survey's lean. The user approves the list. Nothing outside it is removed; a later finding goes back to the user.
3. **Removal.** The red agent applies exactly the approved list, slice by slice, as a cull of tests above. A REWRITE lands before the guard it replaces when that guard is the only coverage. A REWRITE that exposes a real defect is skipped, its guard stays, and the defect goes to the user as its own CR.

A guard over code or data that still earns a place is loosened to presence or absence, never re-recorded.

## Close-out

The CR's close-out order:

1. Merge `develop` into the feature branch, while on it, until behind=0 (multi-track: `worktree-flow.py sync --cr <cr>`).
2. Run the pre-merge gate while the plan's last cycle is still active. That cycle is the VERIFY
   cycle, or the last `fix` cycle appended after it. The gate runs under the orchestrator's own
   id, bound to that cycle:
   - pass `--cycle <last cycle>` on the gate's first run;
   - later runs inherit the binding.
3. `cycle-done`. The finished cycle frees its bindings, the gate's included, so nothing is
   cleared by hand.
4. The merge sign-off.
5. The spec's `**Status:**` flip, a docs-only commit and still the last commit on the branch.
6. The merge: `git flow feature finish` (solo) or `worktree-flow.py finish` (multi-track).
7. `cr-close`.
8. Remove `test-reports/<agent>/` for each agent id that ran for the CR: its RED, GREEN, VERIFY,
   FIX and spec pre-review agents, and each private `--reports` directory a parallel agent used.
   The board holds their runs. The orchestrator's own folder
   stays, because its next run empties it.

Two loops back into a fix cycle:

- **A red gate** is ingested, then `cycle-done` closes the cycle with it, which frees the
  orchestrator's binding. A `fix` cycle is appended (`cycle-add --kind fix`), and the gate runs
  again inside that new last cycle.
- **A sign-off that sends changes back** after `cycle-done` follows the same path.

Every other orchestrator run stays unbound:

- baselines;
- the post-merge develop gate;
- the release's own verification gate, which runs under `--release` (`git-workflow` § Releases);
- the orchestrator's runs for a CR, which carry the release label.

The rest of the close-out:

- Steps 5 and 7 bracket the merge: before the merge, the spec's `**Status:**` flip; after it, `cr-close --commit <merge sha> --agent <id>`, which transitions the CR's tracking state to COMPLETED on the Crucible board and posts `cr-merged` (it takes the merge's sha, so it waits for the merge commit). git flow fast-forwards a one-commit feature, so there is no merge commit then, and `cr-close --commit` takes that one commit. Do NOT hand-edit anything else for it: the README is RELEASE-branch only (version + CI badges) per the project's rules, NEVER a per-CR delivery entry in develop, and NEVER a track's job (parallel tracks editing the shared README collide). Never a `## Close-out` section in the CR spec. Run the stack's `check-cr-close` gate where the stack ships one.
- **A lapsed `**Status:**` flip**, found after the merge, is repaired by a chore on develop, checked against the board.
- **After `cr-close`,** Mainline or Solo lists the category and reconciles each fact naming the
  closed CR (§ "Memory").
- **Read the Crucible plan before the last cycle's `cycle-done`** (every earlier cycle done), **and before proposing a merge, `finish` or `cr-close`** (every cycle, VERIFY included, done).
- **A release-fix CR** follows steps 2–4 and 7: it has no feature branch to sync or merge, and its `cr-close` takes its last commit on the release branch (`git-workflow` § Releases).
- **The close-out's `**Status:**` flip is the LAST commit on the feature branch** — after the merge, touch zero docs for the shipped CR, except a lapsed flip's repair (§ Chores) (`cr-close` is a board write, not a doc edit). Run a post-merge develop gate only when develop moved since the branch point (or several CRs land together); never re-run a gate after a docs-only sync.

## Investigation discipline

- **Read the actual errors first.** For zero or wrong output, read the real errors (dead-letter queue, logs, per-record errors) and rule out trivial causes before instrumenting the machinery. Mainline challenges a track's complex root-cause hypothesis with "what error do the records actually throw?" before relaying it.
- **Report only when complete.** A track drives an investigation to a complete, proven root cause before reporting; Mainline directs and decides on complete facts — it never debugs, and files no CR on a partial finding.
- **A verification question one command can settle is settled in the turn it is noticed** — never carried forward as an open bullet.

## Upstream providers

- **Never start or stop a provider service** (Crucible, Sandesh) — they are not the orchestrator's to run. A down provider is reported and the dependent step held; the workflow degrades gracefully.

## Memory

- **GC principle:** memory holds ONLY what the repo doesn't yet track. The moment a note becomes a repo artifact (CR spec / a CR filed on the board / PRD / DN / README) or is abandoned, DELETE it (keep ≤ a one-line pointer). Duplicated notes rot + burn context every recall.
- **No unilateral writes:** do not write/update shared memory or rules files unilaterally — raise the learning to the coordinator (Mainline), who records it centrally. (Solo: record only with user awareness.)
- **The one home.** Execution knowledge is kept in the project's knowledge store, under the
  category its `.env` names in `KNOWLEDGE_CATEGORY`, and nowhere else:
  - one short fact per item, each with a stable kebab-case key;
  - the same key supersedes;
  - a fact about a CR names its id;
  - the store starts empty.
- **A missing key or store is reported, never worked around.**
  - A project whose `.env` lacks `KNOWLEDGE_CATEGORY` takes the category from its `AGENTS.md`
    and reports that the key is missing from `.env`.
  - A project with neither the key in `.env` nor the category in its `AGENTS.md`: ask the user
    once.
  - A session without the knowledge-store capability reports it, with the remediation the
    project's `AGENTS.md` capability contract names.
  - Execution knowledge never falls back to a file.
- **Reconciled automatically, never on request.** There are three moments:
  - at bootstrap, right after the category is loaded;
  - after every `cr-close`, for each fact naming the closed CR. For a Track's `cr-close`, this
    happens once Mainline confirms it;
  - at shutdown, for each fact the run overtook.

  At each moment, Mainline or Solo checks every fact concerned against the board and the repo. It
  rewrites an overtaken fact under its key, removes one the repo or the board now tracks, and
  reports what changed. A fact is never only flagged for the user's approval. A Track raises the
  facts it finds overtaken to Mainline.
- **The category is listed whole, and kept to 10 facts** (PRD D5, 2026-10-29, amended
  2026-12-11).
  - Every load lists the whole category, page by page, before the run's first remember- or
    remove-class write (a restore runs no lifecycle), because a fact listed or confirmed within
    the last day is the only kind the store keeps from decaying.
  - A category holding more than 10 facts is reported, and reconciled down to 10 by Mainline or
    Solo; a Track reports it.
  - A listing names how many facts it shows of how many. One that shows fewer than its total
    and names no next page is reported to the user:
    - on a store too old to page its listing, with the remediation: the user updates the store
      to a version that pages it (a machine-wide act no agent runs), then restarts the session;
    - on a store that pages it, as facts the store withheld.
  - Nothing is read from an export.
- **A rewrite that changes a fact's text is checked** (PRD D5, amended 2026-12-11).
  - The store must answer that it updated the fact.
  - An answer that it confirmed the fact may have kept the old text: the fact is removed, then
    remembered again.
  - That second write must answer that it remembered the fact; any other answer (that it
    skipped the fact, or merged it into another fact) is reported to the user.
  - Re-confirming a restored fact rewrites the same text, and its confirmed answer is correct.
- **Restored facts are re-confirmed** (PRD D5, 2026-10-29).
  - Why it is needed: a restore brings a fact back at the confidence it was archived with, often
    below the store's archive threshold, and every remember- or remove-class write archives each
    fact below that threshold again.
  - The restored facts are those the listing shows below 30% confidence.
  - So, in order: decide each fact's outcome against the board and the repo; then, before any
    other write, rewrite under its key each restored fact the reconciliation keeps; only then
    make the reconciliation's other writes (removals, other rewrites).
  - When a rewrite leaves another restored fact archived again, that fact is restored by its key
    and rewritten at once.
  - Positive feedback does not re-confirm a fact.
- **What a restore brings back.**
  - The restore matches the category by name, through an archive shared between projects. A
    restored fact that is not this project's is removed at reconciliation and reported.
  - A restored fact the repo or the board already tracks is removed again and reported.
  - A restore can miss facts the store has already pruned; listing the whole category at every
    load is the prevention.
- **The store's limits.**
  - Its fact cap is shared with the store's automatic captures.
  - Decay compounds on every write.
  - A restore has no dry run.
- **What goes there:** only execution knowledge — how this project's work actually runs. Never an orchestrator rule, an agent definition, a ruling that belongs in the PRD or a DN, or a project fact that belongs in `.env` or `AGENTS.md`; those have their own homes.
- **Who writes:** only Mainline or Solo writes facts; a Track reads them, and raises new ones to Mainline, who decides what is recorded.
- **The GC and no-unilateral-write rules still apply** to the knowledge store: a fact the repo comes to track is removed, and nothing is recorded behind the coordinator's back.
